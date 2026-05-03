"""Virtual Lab Simulator — entry point.

Usage:
    python -m llm_collab.simulator.main
    python -m llm_collab.simulator.main -p my_project -m group
"""

import sys
import os
import argparse

# Ensure parent (llm_collab/) is on sys.path for absolute imports
_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _parent not in sys.path:
    sys.path.insert(0, _parent)

import database as db
import llm_chat as app


def sync_session(conv_id):
    """Sync current conversation to knowledge base."""
    print("  正在总结并同步至知识库...")
    try:
        from rag_engine import sync_conversation_to_knowledge
        result = sync_conversation_to_knowledge(conv_id, "导师")
        if "error" in result:
            print(f"  [ERROR] {result['error']}")
        else:
            print(f"  [OK] 已同步 (Knowledge ID: {result['knowledge_id']})")
            preview = result.get("summary", "")[:200]
            print(f"  摘要: {preview}...")
    except Exception as e:
        print(f"  [ERROR] {e}")


def select_project_sim():
    """Project selection. Returns project name, or None to exit program."""
    projects = db.list_projects()
    if not projects:
        print("没有找到项目。请先用 main.py 创建一个项目。")
        print("或直接输入项目名以新建：")
        name = input("Project name: ").strip()
        if not name:
            print("项目名不能为空。")
            return None
        desc = input("Description (optional): ").strip()
        db.create_project(name, desc)
        return name

    print("\n可用项目:")
    for i, p in enumerate(projects):
        print(f"  [{i+1}] {p['name']}  ({p.get('description', '')})")
    print(f"  [0] 退出")
    choice = input("\n选择项目: ").strip()
    if choice == "0":
        return None
    try:
        idx = int(choice) - 1
        if 0 <= idx < len(projects):
            return projects[idx]["name"]
    except ValueError:
        pass
    print("无效选择。")
    return None


def select_mode():
    """Select communication mode. Returns mode string, or None to go back."""
    print("""
  选择对话模式:
    [1] 项目群聊 — LLM 扮演全体组员
    [2] 私聊     — LLM 扮演指定组员
    [3] LLM助手  — 与项目 AI 对话
    [0] 返回项目选择""")
    choice = input("\n选择模式 [1/2/3]: ").strip()
    if choice == "0":
        return None
    mode_map = {"1": "group", "2": "private", "3": "llm"}
    mode = mode_map.get(choice)
    if not mode:
        print("无效选择，默认进入群聊模式。")
        return "group"
    return mode


def main():
    parser = argparse.ArgumentParser(description="Virtual Lab Simulator")
    parser.add_argument("--project", "-p", type=str, help="Project name")
    parser.add_argument("--mode", "-m", type=str, help="Mode: group/private/llm (or 1/2/3)")
    args = parser.parse_args()

    had_cli_project = bool(args.project)
    had_cli_mode = bool(args.mode)

    while True:
        # ── Project selection ──
        if had_cli_project:
            project_name = args.project
            if project_name not in [p["name"] for p in db.list_projects()]:
                print(f"项目 '{project_name}' 不存在。")
                return
        else:
            project_name = select_project_sim()
            if project_name is None:
                return  # User chose exit

        # ── Init project ──
        db.set_project(project_name)
        db.init_db()
        db.seed_users()
        db.init_project_config()

        # Init agent executor workspace
        from .agent_executor import get_executor
        workspace_base = os.path.join(os.path.dirname(os.path.dirname(__file__)), "projects", project_name)
        get_executor().set_workspace(workspace_base)

        advisor = db.get_user_by_name("导师")
        if not advisor:
            print("[ERROR] 导师用户不存在，请先运行 main.py 创建项目。")
            from .agent_executor import cleanup_executor
            cleanup_executor()
            return

        # ── Mode loop ──
        while True:
            if had_cli_mode:
                mode_map = {"1": "group", "2": "private", "3": "llm",
                            "group": "group", "private": "private", "llm": "llm"}
                mode = mode_map.get(args.mode.lower())
                if not mode:
                    print(f"无效模式: {args.mode}。可选: group/private/llm (或 1/2/3)")
                    from .agent_executor import cleanup_executor
                    cleanup_executor()
                    return
                had_cli_mode = False  # Only used once
            else:
                mode = select_mode()
                if mode is None:
                    break  # Back to project selection

            # ── Dispatch ──
            if mode == "group":
                from .group_sim import run_group_simulation
                run_group_simulation(project_name)
            elif mode == "private":
                from .private_sim import run_private_simulation
                run_private_simulation(project_name)
            elif mode == "llm":
                app.run(advisor,is_sim=True)
            
        # CLI project → no looping back
        if had_cli_project:
            from .agent_executor import cleanup_executor
            cleanup_executor()
            return

    from .agent_executor import cleanup_executor
    cleanup_executor()


if __name__ == "__main__":
    main()
