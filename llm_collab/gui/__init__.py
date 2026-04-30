"""GUI for LLM-Collab — QQ/Telegram-style chat interface.

Usage:
    python -m llm_collab.gui
    python -m llm_collab.gui -p my_project -u 导师 -m group
    python -m llm_collab.gui -p my_project -u 导师 -m group --sim
"""

import sys
import os
import argparse

_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _parent not in sys.path:
    sys.path.insert(0, _parent)


def run_gui(project=None, user=None, mode=None, sim=False):
    """Launch the GUI.

    Args:
        project: Project name (None = interactive selection)
        user: User name (None = interactive selection)
        mode: 'group' / 'private' / 'llm' (None = interactive selection)
        sim: Enable simulator mode
    """
    from .app import App
    app = App(project=project, user=user, mode=mode, sim=sim)
    app.run()


def main():
    parser = argparse.ArgumentParser(description="LLM-Collab GUI")
    parser.add_argument("--project", "-p", type=str, help="Project name")
    parser.add_argument("--user", "-u", type=str, help="User name")
    parser.add_argument("--mode", "-m", type=str, help="Mode: group / private / llm")
    parser.add_argument("--sim", "-s", action="store_true", help="Enable simulator mode")
    args = parser.parse_args()

    mode = args.mode
    if mode is not None:
        mode_map = {"1": "group", "2": "private", "3": "llm"}
        mode = mode_map.get(mode.lower(), mode.lower())

    run_gui(project=args.project, user=args.user, mode=mode, sim=args.sim)


if __name__ == "__main__":
    main()
