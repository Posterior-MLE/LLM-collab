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
        session = self.client.session.create(
            directory=char_dir,
            managed_by="sdk",
            title=f"Sim-{character_name}",
        )
        self._sessions[character_name] = session.id
        return session.id

    def execute_task(self, character_name, task, timeout=300):
        session_id = self._get_or_create_session(character_name)
        char_dir = self._char_dir(character_name)
        self.client.session.send_async_message(
            session_id,
            directory=char_dir,
            parts=[{"type": "text", "text": task}],
        )
        return self._wait_for_result(session_id, timeout)

    def _wait_for_result(self, session_id, timeout):
        deadline = time.time() + timeout
        time.sleep(5)
        last_text = None
        stable_count = 0
        while time.time() < deadline:
            current = self._extract_last_assistant_text(session_id)
            if current and current == last_text:
                stable_count += 1
                if stable_count >= 2:
                    return current
            else:
                if current:
                    last_text = current
                stable_count = 0
            time.sleep(5)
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
