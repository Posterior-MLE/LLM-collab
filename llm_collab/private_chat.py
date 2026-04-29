"""1-on-1 private chat between two project members."""

import database as db
import rag_engine as rag
import textwrap


def print_sep(char="─", width=50):
    print(char * width)


def print_bubble(name, message, width=56):
    print(f"  [{name}]")
    wrapped = textwrap.fill(message, width=width, initial_indent="    ", subsequent_indent="    ")
    print(wrapped)


def select_recipient(current_user):
    """Choose who to chat with."""
    users = db.get_users()
    others = [u for u in users if u[0] != current_user[0]]

    if not others:
        print("No other members in this project.")
        return None

    print("\nSelect member to chat with:")
    for i, u in enumerate(others):
        print(f"  [{i+1}] {u[1]} ({u[2]})")

    while True:
        choice = input("\nSelect: ").strip()
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(others):
                return others[idx]
            print("Invalid selection.")
        except ValueError:
            print("Invalid input.")


def _do_private_chat(user, recipient, return_hint="返回主菜单"):
    """Core private chat loop with a given recipient."""
    user_id, user_name, user_role = user
    conv_id = db.get_or_create_private_chat(user_id, recipient[0])

    print(f"\n{'='*50}")
    print(f"  私聊: {user_name} ↔ {recipient[1]}")
    print(f"  命令: /sync /history /ask /exit")
    print(f"{'='*50}\n")

    # Show recent messages
    msgs = db.get_conversation_messages(conv_id)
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
            print(f"\n{return_hint}。")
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
                msgs = db.get_conversation_messages(conv_id)
                print()
                for m in msgs:
                    print_bubble(m[3], m[1])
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
  私聊命令:
    /sync       同步对话至知识库
    /history    查看完整历史
    /ask <问题> 查询知识库
    /exit       返回
""")
            else:
                print(f"[!] 未知命令: {cmd}")
            continue

        # ── Send message ──
        db.add_conversation_message(conv_id, user_id, raw)
        print_bubble(user_name, raw)


def run(user):
    """Enter private chat mode with interactive recipient selection."""
    recipient = select_recipient(user)
    if not recipient:
        return
    _do_private_chat(user, recipient)


def run_with_recipient(user, recipient_user):
    """Enter private chat with a specific recipient (no interactive selection)."""
    _do_private_chat(user, recipient_user, return_hint="返回联系人列表")
