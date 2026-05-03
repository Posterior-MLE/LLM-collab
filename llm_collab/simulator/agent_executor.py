"""AgentExecutor — wraps ai4pa_opencode_sdk for simulator character agents.

Each character gets:
- An isolated workspace directory under projects/<project>/workspaces/<name>/
- An independent OpenCode session (reused across tasks)
- Live task state exposed for real-time monitoring
"""

import json
import os
import threading
import time

from ai4pa_opencode_sdk import OpencodeSDK


class AgentExecutor:
    def __init__(self, base_url, api_key):
        self.client = OpencodeSDK(base_url=base_url, api_key=api_key)
        self._sessions: dict[str, str] = {}       # character_name → session_id
        self._task_states: dict[str, dict] = {}   # character_name → live state
        self._lock = threading.Lock()
        self._base_workspace = None

    def set_workspace(self, base_dir):
        self._base_workspace = os.path.abspath(base_dir)

    def _char_dir(self, character_name):
        if not self._base_workspace:
            raise RuntimeError("Workspace not set. Call set_workspace() first.")
        d = os.path.join(self._base_workspace, "workspaces", character_name)
        os.makedirs(d, exist_ok=True)
        return os.path.abspath(d)

    def _get_or_create_session(self, character_name):
        # Fast path: already cached (read without lock is safe in CPython for str keys)
        sid = self._sessions.get(character_name)
        if sid is not None:
            return sid

        with self._lock:
            # Double-check inside lock
            sid = self._sessions.get(character_name)
            if sid is not None:
                return sid

            char_dir = self._char_dir(character_name)

            session_file = os.path.join(char_dir, "session.json")
            if os.path.exists(session_file):
                try:
                    with open(session_file, "r", encoding="utf-8") as f:
                        stored = json.load(f)
                    stored_id = stored.get("session_id")
                    if stored_id:
                        try:
                            self.client.session.retrieve(stored_id)
                            self.client.session.update(stored_id, directory=char_dir)
                            self._sessions[character_name] = stored_id
                            return stored_id
                        except Exception:
                            pass
                except Exception:
                    pass

            session = self.client.session.create(
                directory=char_dir,
                managed_by="sdk",
                title=f"Sim-{character_name}",
            )
            self._sessions[character_name] = session.id

            try:
                with open(session_file, "w", encoding="utf-8") as f:
                    json.dump({"session_id": session.id, "character": character_name}, f)
            except Exception:
                pass

            return session.id

    # ── Live task state for UI monitoring ──

    def get_task_state(self, character_name) -> dict | None:
        """Return the current execution state for the given character, or None."""
        with self._lock:
            return self._task_states.get(character_name)

    def execute_task_async(self, character_name, task, timeout=600):
        """Start agent execution in a background thread.

        Returns immediately. Use get_task_state() to poll progress.
        When state['status'] becomes 'done', read state['result'].
        """
        with self._lock:
            self._task_states[character_name] = {
                "character_name": character_name,
                "task": task,
                "status": "starting",
                "session_id": None,
                "messages": [],
                "result": None,
                "error": None,
                "started_at": time.time(),
            }

        def _run():
            try:
                self._execute_sync(character_name, task, timeout)
            except Exception as e:
                with self._lock:
                    if character_name in self._task_states:
                        self._task_states[character_name]["status"] = "error"
                        self._task_states[character_name]["error"] = str(e)

        t = threading.Thread(target=_run, daemon=True)
        t.start()

    def _execute_sync(self, character_name, task, timeout):
        """Synchronous execution — called inside the background thread."""
        session_id = self._get_or_create_session(character_name)
        char_dir = self._char_dir(character_name)

        print(f"[Agent] {character_name}: session={session_id}, dir={char_dir}")

        with self._lock:
            self._task_states[character_name]["session_id"] = session_id
            self._task_states[character_name]["status"] = "running"

        full_task = (
            f"你的工作目录是: {char_dir}\n"
            f"请在这个目录下完成所有文件操作。\n\n"
            f"{task}\n\n"
            f"───\n"
            f"任务完成后，请提供一份详细总结，包含以下内容：\n"
            f"1. 你创建或修改了哪些文件，做了什么改动\n"
            f"2. 关键结果、数据或输出\n"
            f"3. 遇到的问题以及如何解决的（如有）\n"
            f"4. 结论或建议\n"
            f"请用中文撰写，要具体、有细节，不要只是泛泛而谈。"
        )

        self.client.session.send_async_message(
            session_id,
            directory=char_dir,
            parts=[{"type": "text", "text": full_task}],
        )

        # Update messages with initial user prompt
        self._snapshot_session_messages(character_name, session_id)
        print(f"[Agent] {character_name}: initial snapshot, {len(self._task_states[character_name]['messages'])} msgs")

        result = self._wait_for_result(character_name, session_id, timeout)
        print(f"[Agent] {character_name}: done, result={result[:100] if result else 'None'}...")

        with self._lock:
            self._task_states[character_name]["result"] = result
            # Don't overwrite timeout — _wait_for_result already sets it
            if self._task_states[character_name].get("status") != "timeout":
                self._task_states[character_name]["status"] = "done"

        # Final snapshot — MUST be outside the lock because
        # _snapshot_session_messages acquires self._lock internally
        # and threading.Lock is NOT reentrant.
        self._snapshot_session_messages(character_name, session_id)

    def _snapshot_session_messages(self, character_name, session_id):
        """Capture all session messages into _task_states for the UI.

        The SDK message.list() returns List[MessageListResponseItem] where each item has:
          - info: Message (Union[UserMessage, AssistantMessage]) — contains role
          - parts: List[Part] — the actual content parts
        """
        messages = []
        try:
            items = self.client.session.message.list(session_id)
            item_list = list(items) if items else []
            for item in item_list:
                d = item.model_dump() if hasattr(item, "model_dump") else item
                info = d.get("info", {})
                role = info.get("role", "unknown")
                parts = d.get("parts", [])

                for p in parts:
                    ptype = p.get("type", "?")

                    if ptype == "text":
                        messages.append({
                            "role": role, "type": "text",
                            "content": p.get("text", "")
                        })

                    elif ptype == "reasoning":
                        messages.append({
                            "role": role, "type": "reasoning",
                            "content": p.get("text", "")
                        })

                    elif ptype == "tool":
                        state = p.get("state", {})
                        status = state.get("status", "?")
                        args = json.dumps(state.get("input", {}), ensure_ascii=False, indent=2)
                        messages.append({
                            "role": role, "type": "tool",
                            "tool": p.get("tool", "?"),
                            "tool_status": status,
                            "tool_input": args[:3000],
                            "tool_output": str(state.get("output", ""))[:3000] if state.get("output") else "",
                            "tool_error": state.get("error", ""),
                            "tool_title": state.get("title", ""),
                        })

                    elif ptype == "step-start":
                        messages.append({
                            "role": role, "type": "step",
                            "content": "▶ 步骤开始"
                        })

                    elif ptype == "step-finish":
                        reason = p.get("reason", "")
                        tokens = p.get("tokens", {})
                        cost = p.get("cost", 0)
                        messages.append({
                            "role": role, "type": "step",
                            "content": f"✓ 步骤结束 · {reason} · tokens: ↑{tokens.get('input', 0)} ↓{tokens.get('output', 0)} · ${cost:.4f}"
                        })

                    elif ptype == "agent":
                        messages.append({
                            "role": role, "type": "agent",
                            "content": f"Agent: {p.get('name', '?')}"
                        })

                    elif ptype == "subtask":
                        messages.append({
                            "role": role, "type": "subtask",
                            "content": p.get("prompt", "")
                        })

                    elif ptype == "retry":
                        error = p.get("error", {})
                        messages.append({
                            "role": role, "type": "retry",
                            "content": f"重试(#{p.get('attempt', '?')}): {error.get('message', '')}"
                        })

                    elif ptype == "snapshot":
                        messages.append({
                            "role": role, "type": "snapshot",
                            "content": p.get("snapshot", "")[:3000]
                        })

                    elif ptype == "patch":
                        files = p.get("files", [])
                        messages.append({
                            "role": role, "type": "patch",
                            "content": f"修改文件: {', '.join(files)}"
                        })

                    elif ptype == "compaction":
                        messages.append({
                            "role": role, "type": "text",
                            "content": "[上下文压缩]" + (" (自动)" if p.get("auto") else "")
                        })

        except Exception as exc:
            import traceback
            messages.append({
                "role": "system", "type": "text",
                "content": f"[消息解析出错: {exc}]\n{traceback.format_exc()}"
            })

        print(f"[Agent] {character_name}: snapshot {len(item_list)} items → {len(messages)} messages")
        with self._lock:
            self._task_states[character_name]["messages"] = messages

    def _wait_for_result(self, character_name, session_id, timeout):
        """Poll session status until idle, updating live messages each cycle.

        Every SDK call runs inside a daemon thread with a hard join() timeout
        so a hung HTTP request can never block the deadline check.

        Two timeout layers:
        - *hard deadline* (default 300s): absolute maximum wait time
        - *stale timeout* (default 90s): if no new messages appear for this
          long, the agent is considered stuck and we return the best text we have
        """
        deadline = time.time() + min(timeout, 300)
        poll_interval = 3
        stale_timeout = 60
        stale_since = None

        time.sleep(poll_interval)

        while time.time() < deadline:
            prev_count = len(
                self._task_states.get(character_name, {}).get("messages", [])
            )
            # ── One poll cycle, fully thread-protected ──
            done_text = self._poll_cycle(character_name, session_id, cycle_timeout=10)
            if done_text:
                return done_text

            curr_count = len(
                self._task_states.get(character_name, {}).get("messages", [])
            )
            if curr_count != prev_count:
                stale_since = None          # new messages → reset staleness
            elif stale_since is None:
                stale_since = time.time()   # start counting

            if stale_since and (time.time() - stale_since) >= stale_timeout:
                with self._lock:
                    if character_name in self._task_states:
                        self._task_states[character_name]["status"] = "done"
                last_text = self._poll_cycle_extract_text(session_id)
                return last_text or "[Agent] 长时间无新输出，任务可能已卡死。"

            time.sleep(poll_interval)

        # ── Hard deadline hit ──
        with self._lock:
            if character_name in self._task_states:
                self._task_states[character_name]["status"] = "timeout"

        last_text = self._poll_cycle_extract_text(session_id)
        if last_text:
            return last_text
        return "[Agent 超时] 任务执行超过时间限制，未能完成。"

    def _poll_cycle(self, character_name, session_id, cycle_timeout):
        """Snapshot + status check + text extraction in one cancellable thread.

        Returns the final assistant text if the agent is idle, None otherwise.
        If the thread does not finish within *cycle_timeout* seconds it is
        abandoned (daemon) and the poll loop keeps spinning.
        """
        result = [None]

        def _cycle():
            try:
                self._snapshot_session_messages(character_name, session_id)
                status = self.client.session.status.retrieve(session_id)
                status_dict = status.model_dump() if hasattr(status, "model_dump") else status
                if status_dict.get("type") == "idle":
                    text = self._extract_all_assistant_text(session_id)
                    if text:
                        result[0] = text
            except Exception:
                pass

        t = threading.Thread(target=_cycle, daemon=True)
        t.start()
        t.join(cycle_timeout)
        if t.is_alive():
            print(f"[Agent] {character_name}: poll cycle timed out after {cycle_timeout}s")
        return result[0]

    def _poll_cycle_extract_text(self, session_id):
        """Extract text with timeout — used for the final attempt after deadline."""
        result = [None]

        def _run():
            try:
                result[0] = self._extract_all_assistant_text(session_id)
            except Exception:
                pass

        t = threading.Thread(target=_run, daemon=True)
        t.start()
        t.join(5)
        return result[0]

    def _extract_all_assistant_text(self, session_id):
        """Extract the final assistant response text from the session messages.

        Collects text/reasoning parts from all assistant-role MessageListResponseItems,
        returns everything after the first text (which is the user's prompt).
        """
        try:
            items = self.client.session.message.list(session_id)
            texts = []
            for item in items:
                d = item.model_dump() if hasattr(item, "model_dump") else item
                info = d.get("info", {})
                role = info.get("role", "unknown")
                parts = d.get("parts", [])
                for p in parts:
                    if p.get("type") in ("text", "reasoning") and p.get("text"):
                        texts.append((role, p["text"]))
            # First text is always the user prompt; return everything after it
            if len(texts) > 1:
                return "\n".join(t[1] for t in texts[1:])
            return None
        except Exception as e:
            return f"[Agent 读取结果失败: {e}]"

    def execute_task(self, character_name, task, timeout=600):
        """Blocking execute — used by CLI. Returns final result text."""
        self.execute_task_async(character_name, task, timeout)
        deadline = time.time() + timeout + 30  # 30s grace beyond _wait_for_result
        while time.time() < deadline:
            state = self.get_task_state(character_name)
            if state and state["status"] in ("done", "error", "timeout"):
                return state.get("result") or state.get("error") or "[Agent 无结果]"
            time.sleep(1)
        # Force timeout if background thread still hasn't finished
        with self._lock:
            if character_name in self._task_states:
                self._task_states[character_name]["status"] = "timeout"
                self._task_states[character_name]["error"] = "Blocking poll timed out"
        return "[Agent 超时] 任务执行超过时间限制。"

    def cleanup(self):
        for name, sid in list(self._sessions.items()):
            try:
                self.client.session.delete(sid)
            except Exception:
                pass
        self._sessions.clear()
        self._task_states.clear()


# ── Singleton ──

_executor = None


def get_executor():
    global _executor
    if _executor is None:
        config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        oc = cfg.get("opencode", {})
        _executor = AgentExecutor(
            base_url=oc.get("base_url", "http://127.0.0.1:4096"),
            api_key=oc.get("api_key", "open"),
        )
    return _executor


def cleanup_executor():
    global _executor
    if _executor is not None:
        _executor.cleanup()
        _executor = None
