"""AgentExecutor — wraps ai4pa_opencode_sdk for simulator character agents.

Each character gets:
- An isolated workspace directory under projects/<project>/workspaces/<name>/
- An independent OpenCode session (reused across tasks)
"""

import json
import os
import time

from ai4pa_opencode_sdk import OpencodeSDK


class AgentExecutor:
    def __init__(self, base_url, api_key):
        self.client = OpencodeSDK(base_url=base_url, api_key=api_key)
        self._sessions = {}       # character_name → session_id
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
        if character_name in self._sessions:
            return self._sessions[character_name]
        char_dir = self._char_dir(character_name)

        # Try to recover persisted session from previous runs
        session_file = os.path.join(char_dir, "session.json")
        if os.path.exists(session_file):
            try:
                with open(session_file, "r", encoding="utf-8") as f:
                    stored = json.load(f)
                stored_id = stored.get("session_id")
                if stored_id:
                    # Verify the session still exists and update its directory
                    # (the stored directory on the server may be stale after restart)
                    try:
                        self.client.session.retrieve(stored_id)
                        self.client.session.update(stored_id, directory=char_dir)
                        self._sessions[character_name] = stored_id
                        return stored_id
                    except Exception:
                        pass  # Session no longer valid, create a new one
            except Exception:
                pass

        # Create new session
        session = self.client.session.create(
            directory=char_dir,
            managed_by="sdk",
            title=f"Sim-{character_name}",
        )
        self._sessions[character_name] = session.id

        # Persist session ID for future runs
        try:
            with open(session_file, "w", encoding="utf-8") as f:
                json.dump({"session_id": session.id, "character": character_name}, f)
        except Exception:
            pass

        return session.id

    def execute_task(self, character_name, task, timeout=600):
        """Send a task to the character's agent and wait for completion.

        The task is prefixed with a workspace hint so the agent knows its CWD.
        Returns the final assistant response text, or a timeout message.
        """
        session_id = self._get_or_create_session(character_name)
        char_dir = self._char_dir(character_name)

        # Prepend workspace context so the agent knows where to work
        full_task = (
            f"你的工作目录是: {char_dir}\n"
            f"请在这个目录下完成所有文件操作。\n\n"
            f"{task}"
        )
        self.client.session.send_async_message(
            session_id,
            directory=char_dir,
            parts=[{"type": "text", "text": full_task}],
        )
        return self._wait_for_result(session_id, timeout)

    def _wait_for_result(self, session_id, timeout):
        """Poll session status until idle, then extract and return the result text.

        Uses session.status.retrieve() which returns an authoritative status:
        - {"type": "idle"}               → agent finished, we can return
        - {"type": "wait-tool-result"}   → agent is waiting for a tool (keep polling)
        - {"type": "retry"}              → agent hit an error and is retrying (keep polling)

        This is far more reliable than text-stability heuristics — it correctly
        handles long-running tool executions without premature return.
        """
        deadline = time.time() + timeout
        poll_interval = 3  # Status checks are lightweight, poll frequently

        # Give the agent a moment to start processing
        time.sleep(poll_interval)

        while time.time() < deadline:
            try:
                status = self.client.session.status.retrieve(session_id)
                status_dict = status.model_dump() if hasattr(status, "model_dump") else status
                if status_dict.get("type") == "idle":
                    text = self._extract_last_assistant_text(session_id)
                    if text:
                        return text
                    # Rare edge case: idle but no text yet (agent may still be writing)
            except Exception:
                pass  # Status check failed, keep polling

            time.sleep(poll_interval)

        # Timeout: return whatever partial text we have
        last_text = self._extract_last_assistant_text(session_id)
        if last_text:
            return last_text
        return "[Agent 超时] 任务执行超过时间限制，未能完成。"

    def _extract_last_assistant_text(self, session_id):
        try:
            messages = self.client.session.message.list(session_id)
            texts = []
            for msg in messages:
                d = msg.model_dump() if hasattr(msg, "model_dump") else msg
                parts = d.get("parts", [])
                for p in parts:
                    if p.get("type") == "text" and p.get("text"):
                        texts.append(p["text"])
            # First text is the user message, subsequent ones are assistant responses
            if len(texts) > 1:
                return "\n".join(texts[1:])
            return None
        except Exception as e:
            return f"[Agent 读取结果失败: {e}]"

    def cleanup(self):
        for name, sid in list(self._sessions.items()):
            try:
                self.client.session.delete(sid)
            except Exception:
                pass
        self._sessions.clear()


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
