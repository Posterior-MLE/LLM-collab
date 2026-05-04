"""Virtual Lab Simulator — LLM 角色扮演模拟环境。
人类用户为项目管理员，其他成员由 LLM 角色扮演。
支持群聊 / 私聊模式，角色配置可在项目设置中自定义。
"""

import sys
import os

# Ensure llm_collab/ is on sys.path so sub-modules can do `import database` etc.
_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _parent not in sys.path:
    sys.path.insert(0, _parent)
