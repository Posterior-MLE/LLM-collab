"""Mode 1: Group chat simulation — LLM plays all three team members."""

import database as db
import llm_chat as app

from .characters import OTHER_MEMBERS, CHARACTERS
from .display import print_bubble
from .simulation import simulate_responses, generate_agent_report
from .agent_executor import get_executor

# Will be imported from main to avoid circular import
_sync_session = None


def _get_sync():
    global _sync_session
    if _sync_session is None:
        from .main import sync_session as _ss
        _sync_session = _ss
    return _sync_session


def run_group_simulation(project_name):
    """Group chat with LLM playing all three team members."""
    advisor = db.get_user_by_name("导师")
    others = [db.get_user_by_name(n) for n in OTHER_MEMBERS]
    other_ids = [u[0] for u in others if u]

    conv_id = db.create_conversation(
        topic=f"Virtual Lab Session — {project_name}",
        created_by=advisor[0],
        participant_ids=other_ids,
        chat_type="group",
    )

    print(f"\n{'='*60}")
    print(f"  群聊模拟 — {project_name}")
    print(f"  你扮演: 导师  |  LLM 扮演: 老组员A, 老组员B, 新组员C")
    print(f"{'='*60}")
    print("  直接输入消息即可群聊。")
    print("  命令: /sync /history /ask /send /knowledge /exit")
    print("  系统: /inbox /users /kb /conversations /help")
    print(f"{'='*60}\n")

    history = []
    line_count = 0

    while True:
        try:
            raw = input("你 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n\n会话结束。输入 /sync 可将对话同步至知识库。")
            break

        if not raw:
            continue

        if raw.startswith("/"):
            parts = raw.split(maxsplit=1)
            cmd = parts[0].lower()
            args = parts[1] if len(parts) > 1 else ""

            if cmd == "/exit":
                print("会话结束。")
                yn = input("同步本次对话至知识库? (y/n): ").strip().lower()
                if yn == "y":
                    _get_sync()(conv_id)
                break

            elif cmd == "/sync":
                _get_sync()(conv_id)

            elif cmd == "/history":
                print()
                for entry in history:
                    print_bubble(entry["name"], entry["message"])
                print()

            elif cmd == "/send":
                if not args:
                    print("[!] 用法: /send <消息>")
                else:
                    app.cmd_send("导师", args)

            elif cmd == "/knowledge":
                if not args:
                    print("[!] 用法: /knowledge <内容>")
                else:
                    app.cmd_commit("导师", args)

            elif cmd == "/ask":
                if not args:
                    print("[!] 用法: /ask <问题>")
                else:
                    app.cmd_ask("导师", args, is_sim=True) 

            elif cmd == "/inbox":
                app.cmd_inbox("导师")

            elif cmd == "/users":
                app.cmd_users()

            elif cmd == "/conversations":
                app.cmd_conversations("导师")

            elif cmd == "/conversation":
                try:
                    cid = int(args.strip())
                    app.cmd_conversation("导师", cid)
                except ValueError:
                    print("[!] 用法: /conversation <id>")

            elif cmd == "/conv_new":
                if not args:
                    print("[!] 用法: /conv_new <主题> @user1 @user2")
                else:
                    app.cmd_conversation_new("导师", args)

            elif cmd == "/reply":
                parts2 = args.split(maxsplit=1)
                try:
                    cid = int(parts2[0])
                    msg = parts2[1] if len(parts2) > 1 else ""
                    if not msg:
                        print("[!] 用法: /reply <conv_id> <消息>")
                    else:
                        app.cmd_reply("导师", cid, msg)
                except (ValueError, IndexError):
                    print("[!] 用法: /reply <conv_id> <消息>")

            elif cmd == "/kb":
                app.cmd_kb()

            elif cmd == "/help":
                print("""
  群聊命令:
    /sync              同步当前对话至知识库
    /history           查看本次对话历史
    /ask <问题>        查询知识库
    /exit              退出（可同步）

  系统命令:
    /send <消息>        经LLM路由发送消息给指定成员
    /knowledge <内容>   直接提交知识到知识库
    /inbox             查看待处理消息
    /users             查看团队成员
    /kb                查看知识库条目
    /conversations     查看对话列表
    /conversation <id> 查看指定对话
    /conv_new <主题> @u 创建新对话
    /reply <cid> <msg> 回复对话
    /help              显示此帮助
""")

            else:
                print(f"[!] 未知命令: {cmd}。输入 /help 查看可用命令。")
            continue

        # ── Process human message ──
        db.add_conversation_message(conv_id, advisor[0], raw)
        history.append({"name": "导师", "message": raw})
        line_count += 1

        # Generate LLM responses
        print("  (团队成员正在输入...)")
        try:
            responses = simulate_responses(history, raw)
        except Exception as e:
            print(f"\n[ERROR] LLM 调用失败: {e}")
            continue

        # Display messages first, collect agent tasks
        agent_tasks = []
        for r in responses:
            name = r.get("name", "")
            msg = r.get("message", "")
            if not name or not msg:
                continue
            user = db.get_user_by_name(name)
            if user:
                db.add_conversation_message(conv_id, user[0], msg)
            history.append({"name": name, "message": msg})
            print_bubble(name, msg)
            line_count += 1

            knowledge = r.get("knowledge")
            if knowledge and isinstance(knowledge, str) and knowledge.strip():
                try:
                    from rag_engine import store_knowledge
                    store_knowledge(knowledge, name, source_type="message")
                    print(f"    [已自动存入知识库: {knowledge[:60]}...]")
                except Exception as e:
                    print(f"    [知识存储失败: {e}]")

            agent_task = r.get("agent_task")
            if agent_task and isinstance(agent_task, dict):
                task_desc = agent_task.get("task", "")
                if task_desc:
                    persona = CHARACTERS[name]["persona"]
                    agent_tasks.append((name, task_desc, persona))
                    print(f"  [{name} 正在执行任务: {task_desc}]")

        # ── Parallel agent execution ──
        if agent_tasks:
            from concurrent.futures import ThreadPoolExecutor, as_completed

            def run_one(name, task_desc, persona):
                try:
                    task_result = get_executor().execute_task(name, task_desc)
                except Exception as e:
                    task_result = f"[Agent 执行失败: {e}]"
                try:
                    report = generate_agent_report(name, persona, task_desc, task_result, context=history)
                except Exception:
                    report = {"name": name, "message": f"任务执行完成。\n\n{task_result[:500]}", "knowledge": None}
                return name, report

            with ThreadPoolExecutor(max_workers=len(agent_tasks)) as executor:
                futures = {executor.submit(run_one, name, td, p): name for name, td, p in agent_tasks}
                for future in as_completed(futures):
                    name, report = future.result()
                    report_msg = report.get("message", "")
                    if report_msg:
                        user = db.get_user_by_name(name)
                        if user:
                            db.add_conversation_message(conv_id, user[0], report_msg)
                        history.append({"name": name, "message": report_msg})
                        print(f"\n  [{name} 执行完成]")
                        print_bubble(name, report_msg)
                        line_count += 1

                        report_knowledge = report.get("knowledge")
                        if report_knowledge and isinstance(report_knowledge, str) and report_knowledge.strip():
                            try:
                                from rag_engine import store_knowledge
                                store_knowledge(report_knowledge, name, source_type="message")
                                print(f"    [已自动存入知识库: {report_knowledge[:60]}...]")
                            except Exception as e:
                                print(f"    [知识存储失败: {e}]")

        if line_count > 0 and line_count % 15 == 0:
            print(f"\n  [提示] 对话已进行 {line_count} 轮，输入 /sync 可同步至知识库。")
