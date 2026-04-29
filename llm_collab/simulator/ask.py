"""Simulator private-chat redirect — LLM plays the selected character.

Used to replace private_chat.run_with_recipient when entering private chat
from the simulator's /ask flow, so the LLM generates responses instead of
waiting for a second human user.
"""

import database as db
import rag_engine as rag

from .characters import CHARACTERS
from .display import print_bubble
from .simulation import simulate_single_response


def sim_private_chat(user, recipient):
    """1-on-1 private chat where the LLM plays the recipient."""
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
            response = simulate_single_response(char_name, char_info["persona"], history, raw)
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
        else:
            print(f"  ({char_name}没有回复)")
