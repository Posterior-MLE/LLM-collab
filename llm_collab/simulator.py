#!/usr/bin/env python3
"""Virtual Lab Simulator — LLM 角色扮演模拟环境。

人类用户固定扮演「导师」，其余三人（老组员A/B、新组员C）由 LLM 角色扮演。
遵循新架构三种模式：群聊 / 私聊 / LLM助手。

Usage:
    python simulator.py
    python simulator.py --project my_research
    python simulator.py -p my_research -m group
"""

import sys
import os

# Ensure llm_collab/ is on path
_parent = os.path.dirname(os.path.abspath(__file__))
if _parent not in sys.path:
    sys.path.insert(0, _parent)

from simulator.main import main

if __name__ == "__main__":
    main()
