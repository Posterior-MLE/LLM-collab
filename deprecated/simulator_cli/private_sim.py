"""Mode 2: Private chat simulation — LLM plays the selected character."""

import database as db
import llm_chat as app
import rag_engine as rag

from .characters import OTHER_MEMBERS, CHARACTERS
from .display import print_bubble
from .simulation import simulate_single_response, generate_agent_report
from .agent_executor import get_executor

# Lazy import to avoid circular dependency
_sync_session = None


def _get_sync():
    global _sync_session
    if _sync_session is None:
        from .main import sync_session as _ss
        _sync_session = _ss
    return _sync_session


def run_private_simulation(project_name):
    """1-on-1 private chat with LLM playing the selected character."""
    advisor = db.get_user_by_name("导师")

    print("\n选择私聊对象:")
    for i, name in enumerate(OTHER_MEMBERS):
        info = CHARACTERS[name]
        print(f"  [{i+1}] {name} — {info['role']}")

    choice = input("\n选择: ").strip()
    try:
        idx = int(choice) - 1
        if not (0 <= idx < len(OTHER_MEMBERS)):
            print("无效选择。")
            return
    except ValueError:
        print("无效输入。")
        return

    char_name = OTHER_MEMBERS[idx]
    char_info = CHARACTERS[char_name]
    recipient = db.get_user_by_name(char_name)
    if not recipient:
        print(f"[ERROR] 用户 '{char_name}' 不存在。")
        return

    conv_id = db.get_or_create_private_chat(advisor[0], recipient[0])

    print(f"\n{'='*60}")
    print(f"  私聊模拟 — {project_name}")
    print(f"  你扮演: 导师  |  LLM 扮演: {char_name}")
    print(f"  命令: /sync /history /ask /exit")
    print(f"{'='*60}\n")

    # Load and display recent history
    msgs = db.get_conversation_messages(conv_id)
    history = []
    if msgs:
        recent = msgs[-10:]
        if len(msgs) > 10:
            print(f"  ... ({len(msgs) - 10} earlier messages) ...\n")
        for m in recent:
            print_bubble(m[3], m[1])
            history.append({"name": m[3], "message": m[1]})
        print()

    # Build LLM context from both group chat and private chat
    group_cid = db.get_or_create_group_chat(db._active_project)
    group_msgs = db.get_conversation_messages(group_cid)
    seen = set()
    merged = []
    for m in group_msgs + msgs:
        if m[0] not in seen:
            seen.add(m[0])
            merged.append(m)
    merged.sort(key=lambda m: m[2])
    llm_context = [{"name": m[3], "message": m[1]} for m in merged]

    while True:
        try:
            raw = input("你 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n\n会话结束。")
            break

        if not raw:
            continue

        if raw.startswith("/"):
            parts = raw.split(maxsplit=1)
            cmd = parts[0].lower()
            args = parts[1] if len(parts) > 1 else ""

            if cmd == "/exit":
                break

            elif cmd == "/sync":
                _get_sync()(conv_id)

            elif cmd == "/history":
                print()
                for entry in history:
                    print_bubble(entry["name"], entry["message"])
                print()

            elif cmd == "/ask":
                if not args:
                    print("[!] 用法: /ask <问题>")
                else:
                    app.cmd_ask("导师", args, is_sim=True)

            elif cmd == "/help":
                print("""
  私聊命令:
    /sync       同步对话至知识库
    /history    查看本次对话历史
    /ask <问题> 查询知识库
    /exit       退出
""")
            else:
                print(f"[!] 未知命令: {cmd}")
            continue

        # ── Process human message ──
        db.add_conversation_message(conv_id, advisor[0], raw)
        history.append({"name": "导师", "message": raw})

        # Generate LLM response
        print(f"  ({char_name}正在输入...)")
        try:
            response = simulate_single_response(char_name, char_info["persona"], llm_context, raw)
        except Exception as e:
            print(f"\n[ERROR] LLM 调用失败: {e}")
            continue

        if response:
            msg = response.get("message", "")
            if msg:
                db.add_conversation_message(conv_id, recipient[0], msg)
                history.append({"name": char_name, "message": msg})
                print_bubble(char_name, msg)

                knowledge = response.get("knowledge")
                if knowledge and isinstance(knowledge, str) and knowledge.strip():
                    try:
                        from rag_engine import store_knowledge
                        store_knowledge(knowledge, char_name, source_type="message")
                        print(f"    [已自动存入知识库: {knowledge[:60]}...]")
                    except Exception as e:
                        print(f"    [知识存储失败: {e}]")

            agent_task = response.get("agent_task")
            if agent_task and isinstance(agent_task, dict):
                task_desc = agent_task.get("task", "")
                if task_desc:
                    print(f"\n  [{char_name} 正在执行任务: {task_desc}]")
                    try:
                        task_result = get_executor().execute_task(char_name, task_desc)
                    except Exception as e:
                        task_result = f"[Agent 执行失败: {e}]"

                    try:
                        persona = CHARACTERS[char_name]["persona"]
                        report = generate_agent_report(char_name, persona, task_desc, task_result, context=llm_context)
                    except Exception:
                        report = {"name": char_name, "message": f"任务执行完成。\n\n{task_result[:500]}", "knowledge": None}

                    report_msg = report.get("message", "")
                    if report_msg:
                        db.add_conversation_message(conv_id, recipient[0], report_msg)
                        history.append({"name": char_name, "message": report_msg})
                        print_bubble(char_name, report_msg)

                        report_knowledge = report.get("knowledge")
                        if report_knowledge and isinstance(report_knowledge, str) and report_knowledge.strip():
                            try:
                                from rag_engine import store_knowledge
                                store_knowledge(report_knowledge, char_name, source_type="message")
                                print(f"    [已自动存入知识库: {report_knowledge[:60]}...]")
                            except Exception as e:
                                print(f"    [知识存储失败: {e}]")
        else:
            print(f"  ({char_name}没有回复)")


def sim_private_chat(user, recipient):
    """1-on-1 private chat where the LLM plays the recipient.
    Called from llm_chat._enter_contact_selection when is_sim=True."""
    user_id, user_name, user_role = user
    char_name = recipient[1]
    char_info = CHARACTERS.get(char_name)
    if not char_info:
        print(f"[ERROR] 角色 '{char_name}' 未定义。")
        return

    conv_id = db.get_or_create_private_chat(user_id, recipient[0])

    print(f"\n{'='*50}")
    print(f"  私聊: {user_name} ↔ {char_name} (LLM 扮演)")
    print(f"  命令: /history /ask /exit")
    print(f"{'='*50}\n")

    msgs = db.get_conversation_messages(conv_id)
    history = []
    if msgs:
        recent = msgs[-10:]
        if len(msgs) > 10:
            print(f"  ... ({len(msgs) - 10} earlier messages) ...\n")
        for m in recent:
            print_bubble(m[3], m[1])
            history.append({"name": m[3], "message": m[1]})
        print()

    # Build LLM context from both group chat and private chat
    group_cid = db.get_or_create_group_chat(db._active_project)
    group_msgs = db.get_conversation_messages(group_cid)
    seen = set()
    merged = []
    for m in group_msgs + msgs:
        if m[0] not in seen:
            seen.add(m[0])
            merged.append(m)
    merged.sort(key=lambda m: m[2])
    llm_context = [{"name": m[3], "message": m[1]} for m in merged]

    while True:
        try:
            raw = input("你 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n会话结束。")
            break

        if not raw:
            continue

        if raw.startswith("/"):
            parts = raw.split(maxsplit=1)
            cmd = parts[0].lower()
            args = parts[1] if len(parts) > 1 else ""

            if cmd == "/exit":
                break

            elif cmd == "/history":
                print()
                for entry in history:
                    print_bubble(entry["name"], entry["message"])
                print()

            elif cmd == "/ask":
                if not args:
                    print("[!] 用法: /ask <问题>")
                else:
                    print()
                    try:
                        result = rag.answer_question(args, user_name)
                        if result["found"]:
                            print(f"  [知识库] {result['answer']}")
                        else:
                            print(f"  [知识库] {result.get('message', '无结果')}")
                    except Exception as e:
                        print(f"  [ERROR] {e}")
                    print()

            elif cmd == "/help":
                print("""
  私聊命令:
    /history    查看本次对话历史
    /ask <问题> 查询知识库
    /exit       返回联系人列表
""")
            else:
                print(f"[!] 未知命令: {cmd}")
            continue

        # ── Human message ──
        db.add_conversation_message(conv_id, user_id, raw)
        history.append({"name": user_name, "message": raw})

        # ── LLM response ──
        print(f"  ({char_name}正在输入...)")
        try:
            response = simulate_single_response(char_name, char_info["persona"], llm_context, raw)
        except Exception as e:
            print(f"\n[ERROR] LLM 调用失败: {e}")
            continue

        if response:
            msg = response.get("message", "")
            if msg:
                db.add_conversation_message(conv_id, recipient[0], msg)
                history.append({"name": char_name, "message": msg})
                print_bubble(char_name, msg)

                knowledge = response.get("knowledge")
                if knowledge and isinstance(knowledge, str) and knowledge.strip():
                    try:
                        from rag_engine import store_knowledge
                        store_knowledge(knowledge, char_name, source_type="message")
                        print(f"    [已自动存入知识库: {knowledge[:60]}...]")
                    except Exception as e:
                        print(f"    [知识存储失败: {e}]")

            agent_task = response.get("agent_task")
            if agent_task and isinstance(agent_task, dict):
                task_desc = agent_task.get("task", "")
                if task_desc:
                    print(f"\n  [{char_name} 正在执行任务: {task_desc}]")
                    try:
                        task_result = get_executor().execute_task(char_name, task_desc)
                    except Exception as e:
                        task_result = f"[Agent 执行失败: {e}]"

                    try:
                        persona = CHARACTERS[char_name]["persona"]
                        report = generate_agent_report(char_name, persona, task_desc, task_result, context=llm_context)
                    except Exception:
                        report = {"name": char_name, "message": f"任务执行完成。\n\n{task_result[:500]}", "knowledge": None}

                    report_msg = report.get("message", "")
                    if report_msg:
                        db.add_conversation_message(conv_id, recipient[0], report_msg)
                        history.append({"name": char_name, "message": report_msg})
                        print_bubble(char_name, report_msg)

                        report_knowledge = report.get("knowledge")
                        if report_knowledge and isinstance(report_knowledge, str) and report_knowledge.strip():
                            try:
                                from rag_engine import store_knowledge
                                store_knowledge(report_knowledge, char_name, source_type="message")
                                print(f"    [已自动存入知识库: {report_knowledge[:60]}...]")
                            except Exception as e:
                                print(f"    [知识存储失败: {e}]")
        else:
            print(f"  ({char_name}没有回复)")
