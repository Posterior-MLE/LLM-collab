"""Project group chat — all members in one conversation."""

import database as db
import llm_client as llm
import rag_engine as rag
import textwrap


def print_sep(char="─", width=50):
    print(char * width)


def print_bubble(name, message, width=56):
    print(f"  [{name}]")
    wrapped = textwrap.fill(message, width=width, initial_indent="    ", subsequent_indent="    ")
    print(wrapped)


def run(user):
    """Enter project group chat."""
    user_id, user_name, user_role = user
    conv_id = db.get_or_create_group_chat(db.get_active_project())

    # Ensure current user is a participant
    conv = db.get_conversation(conv_id)
    participant_names = {p[0] for p in conv["participants"]}
    if user_name not in participant_names:
        import database as _db
        conn = _db.get_conn()
        conn.execute("INSERT INTO conversation_participants (conversation_id, user_id) VALUES (?, ?)",
                     (conv_id, user_id))
        conn.commit()
        conn.close()

    auto_sync_n = int(db.get_project_config("auto_sync_count", "0"))
    msg_count = db.get_conversation_message_count(conv_id)

    print(f"\n{'='*50}")
    print(f"  项目群聊 — {db.get_active_project()}")
    print(f"  成员: {', '.join(sorted(participant_names))}")
    print(f"  命令: /sync /history /members /ask /exit")
    if auto_sync_n > 0:
        print(f"  自动同步: 每 {auto_sync_n} 条消息")
    print(f"{'='*50}\n")

    # Show recent messages
    msgs = conv.get("messages", [])
    if msgs:
        recent = msgs[-10:]
        if len(msgs) > 10:
            print(f"  ... ({len(msgs) - 10} earlier messages) ...\n")
        for m in recent:
            print_bubble(m[3], m[1])
        print()

    while True:
        try:
            raw = input("你 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n返回主菜单。")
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
                if not db.is_admin(user_id):
                    print("[!] 只有管理员可以同步群聊至知识库。")
                    continue
                print("  正在同步...")
                try:
                    result = rag.sync_conversation_to_knowledge(conv_id, user_name)
                    if "error" in result:
                        print(f"  [ERROR] {result['error']}")
                    else:
                        print(f"  [OK] 已同步 (Knowledge ID: {result['knowledge_id']})")
                        print(f"  摘要: {result['summary'][:150]}...")
                except Exception as e:
                    print(f"  [ERROR] {e}")

            elif cmd == "/history":
                conv = db.get_conversation(conv_id)
                msgs = conv.get("messages", [])
                print()
                for m in msgs:
                    print_bubble(m[3], m[1])
                print()

            elif cmd == "/members":
                conv = db.get_conversation(conv_id)
                print(f"\n  群成员 ({len(conv['participants'])}):")
                is_admin = db.is_admin(user_id)
                for p in conv["participants"]:
                    star = " [管理员]" if p[0] == db.get_admin()[1] else ""
                    print(f"    - {p[0]} ({p[1]}){star}")
                print()

            elif cmd == "/ask":
                if not args:
                    print("[!] 用法: /ask <问题>")
                    continue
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
  群聊命令:
    /sync       同步对话至知识库 (管理员)
    /history    查看完整历史
    /members    查看群成员
    /ask <问题> 查询知识库
    /exit       返回主菜单
""")
            else:
                print(f"[!] 未知命令: {cmd}")
            continue

        # ── Send message ──
        db.add_conversation_message(conv_id, user_id, raw)
        print_bubble(user_name, raw)
        msg_count += 1

        # Auto-sync check
        if auto_sync_n > 0 and msg_count > 0 and msg_count % auto_sync_n == 0:
            print(f"  [自动同步中...]")
            try:
                result = rag.sync_conversation_to_knowledge(conv_id, user_name)
                if "error" not in result:
                    print(f"  [已自动同步 #{result['knowledge_id']}]")
            except Exception:
                pass
