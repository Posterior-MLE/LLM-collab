#!/usr/bin/env python3
"""LLM-Collab: Research Collaboration System with LLM Central Router.

Usage:
    python main.py
    python main.py -p my_project -u 导师
    python main.py -p my_project -u 导师 -m group
"""

import sys
import os
import argparse
import json
import database as db


def check_config():
    config_path = os.path.join(os.path.dirname(__file__), "config.json")
    with open(config_path, "r") as f:
        cfg = json.load(f)
    for section in ["llm", "embedding"]:
        key = cfg[section]["api_key"]
        if key.startswith("${"):
            env_var = key[2:-1]
            if not os.environ.get(env_var):
                print(f"[WARN] Environment variable '{env_var}' is not set.")
                print(f"       Set it or edit config.json before running.")
                return False
        elif "your_api_key" in key or key == "sk-":
            print(f"[WARN] Please configure your {section} api_key in config.json!")
            return False
    return True


def select_project():
    """Select or create a project at startup."""
    projects = db.list_projects()

    print(f"\n{'='*50}")
    print(f"  LLM-Collab")
    print(f"{'='*50}\n")

    if not projects:
        print("No projects found. Let's create one.")
        name = input("Project name: ").strip()
        if not name:
            name = "default"
        desc = input("Description (optional): ").strip()
        db.create_project(name, desc)
        print(f"[OK] Project '{name}' created.")
        return name

    print("Projects:")
    for i, p in enumerate(projects):
        print(f"  [{i+1}] {p['name']}  ({p.get('description', '')})")
    print(f"  [n] Create new project")

    while True:
        choice = input("\nSelect: ").strip()
        if choice.lower() == "n":
            name = input("Project name: ").strip()
            if not name:
                print("Name cannot be empty.")
                continue
            desc = input("Description (optional): ").strip()
            ok = db.create_project(name, desc)
            if not ok:
                print(f"Project '{name}' already exists. Switching to it.")
                db.set_project(name)
            else:
                print(f"[OK] Project '{name}' created.")
            return name
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(projects):
                return projects[idx]["name"]
            print("Invalid selection.")
        except ValueError:
            print("Invalid input.")


def select_user():
    """Select user identity."""
    users = db.get_users()
    print("\nTeam members:")
    for i, u in enumerate(users):
        print(f"  [{i+1}] {u[1]} ({u[2]})")

    while True:
        choice = input("\nSelect user: ").strip()
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(users):
                return users[idx]
            print("Invalid selection.")
        except ValueError:
            print("Invalid input.")


def select_mode(user):
    """Select communication mode."""
    print(f"\nLogged in as: {user[1]}")
    print(f"\nCommunication modes:")
    print(f"  [1] 项目群聊  — chat with everyone in the project")
    print(f"  [2] 私聊      — 1-on-1 with a member")
    print(f"  [3] LLM 助手  — chat with project AI assistant")

    while True:
        choice = input("\nSelect mode [1/2/3]: ").strip()
        if choice in ("1", "2", "3"):
            return int(choice)
        print("Invalid. Enter 1, 2, or 3.")


def main():
    parser = argparse.ArgumentParser(description="LLM-Collab Research Collaboration System")
    parser.add_argument("--project", "-p", type=str, help="Project name")
    parser.add_argument("--user", "-u", type=str, help="User name")
    parser.add_argument("--mode", "-m", type=str, choices=["group", "private", "llm", "1", "2", "3"],
                        help="Mode: group(1), private(2), llm(3)")
    args = parser.parse_args()

    if not check_config():
        return

    # ── Project ──
    if args.project:
        if args.project not in [p["name"] for p in db.list_projects()]:
            print(f"Project '{args.project}' not found. Create it first:")
            desc = input("Description (optional): ").strip()
            db.create_project(args.project, desc)
            print(f"[OK] Created.")
        db.set_project(args.project)
        db.init_db()
        db.seed_users()
        db.init_project_config()
    else:
        project_name = select_project()
        db.set_project(project_name)
        db.init_db()
        db.seed_users()
        db.init_project_config()

    # ── User ──
    if args.user:
        user = db.get_user_by_name(args.user)
        if not user:
            print(f"User '{args.user}' not found.")
            return
    else:
        user = select_user()

    # ── Mode ──
    if args.mode:
        mode = {"group": 1, "1": 1, "private": 2, "2": 2, "llm": 3, "3": 3}[args.mode]
    else:
        mode = select_mode(user)

    # ── Dispatch ──
    project_name = db.get_active_project()
    print(f"\nProject: {project_name}  |  User: {user[1]}")

    if mode == 1:
        from cli import group_chat
        group_chat.run(user)
    elif mode == 2:
        from cli import private_chat
        private_chat.run(user)
    elif mode == 3:
        import llm_chat
        llm_chat.run(user)


if __name__ == "__main__":
    main()
