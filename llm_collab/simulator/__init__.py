"""Virtual Lab Simulator — LLM 角色扮演模拟环境。
人类用户固定扮演「导师」，其余三人由 LLM 角色扮演。
支持三种模式：群聊 / 私聊 / LLM助手。
"""

import sys
import os

# Ensure llm_collab/ is on sys.path so sub-modules can do `import database` etc.
_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _parent not in sys.path:
    sys.path.insert(0, _parent)
