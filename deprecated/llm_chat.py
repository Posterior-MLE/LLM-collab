"""LLM Assistant — chat with the project's AI, with /send, /ask, /commit."""

import database as db
import llm_client as llm
import router
import rag_engine as rag
from cli import private_chat


def print_sep(char="─", width=50):
    print(char * width)


def run(user,is_sim = False):
    """Enter LLM assistant mode."""
    user_id, user_name, user_role = user
    project_name = db.get_active_project()
    conv_id = db.get_or_create_llm_chat(user_id)

    print(f"\n{'='*50}")
    print(f"  LLM 助手 — {project_name}")
    print(f"  User: {user_name}")
    print(f"  命令: /send /ask /commit /inbox /kb /users /history /help /exit")
    print(f"  直接输入文字与 LLM 对话")
    print(f"{'='*50}\n")

    while True:
        try:
            raw = input(f"[{user_name} → LLM]> ").strip()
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

            elif cmd == "/send":
                if not args:
                    print("[!] 用法: /send <消息>")
                    continue
                cmd_send(user_name, args)

            elif cmd == "/ask":
                if not args:
                    print("[!] 用法: /ask <问题>")
                    continue
                cmd_ask(user_name, args,is_sim=is_sim)

            elif cmd == "/commit":
                if not args:
                    print("[!] 用法: /commit <知识内容>")
                    continue
                cmd_commit(user_name, args)

            elif cmd == "/inbox":
                cmd_inbox(user_name)

            elif cmd == "/kb":
                cmd_kb()

            elif cmd == "/users":
                cmd_users()

            elif cmd == "/history":
                msgs = db.get_conversation_messages(conv_id)
                print()
                if not msgs:
                    print("  暂无对话历史。")
                for m in msgs:
                    print(f"  [{m[3]}] {m[1]}")
                print()

            elif cmd == "/help":
                print("""
  LLM 助手命令:
    /send <消息>   经LLM路由发送消息给项目成员
    /ask <问题>    RAG查询知识库
    /commit <内容>  提交知识到知识库
    /inbox         查看待处理消息
    /kb            查看知识库条目
    /users         查看项目成员
    /history       当前对话历史
    /exit          返回主菜单

  直接输入文字即可与LLM对话。
""")
            else:
                print(f"[!] 未知命令: {cmd}。直接输入文字与LLM对话，或 /help 查看命令。")
            continue

        # ── Free chat with LLM ──
        db.add_conversation_message(conv_id, user_id, raw)
        print("  (LLM 思考中...)")
        try:
            system = f"""你是项目"{project_name}"的AI助手。你了解该项目的知识库，可以帮助用户解决问题。
回答简洁、专业、有帮助。如果知识库中有相关信息，可以引用。始终用中文回复。"""
            reply = llm.chat(system, raw)
            db.add_conversation_message(conv_id, user_id, f"[LLM] {reply}")
            print(f"  [LLM] {reply}")
        except Exception as e:
            print(f"  [ERROR] LLM 调用失败: {e}")


# ── Public command handlers (also used by simulator) ──

def cmd_send(user_name, content):
    """Route a message through LLM router."""
    print_sep()
    print(f"[SEND] {user_name}: {content[:80]}...")
    print("Analyzing via LLM router...")

    try:
        result = router.route_message(user_name, content)
    except Exception as e:
        print(f"[ERROR] LLM call failed: {e}")
        return

    if "error" in result:
        print(f"[ERROR] {result['error']}")
        return

    print(f"\nIntent: {result['intent']}")
    if not result["routes"]:
        print("No recipients identified. Message stored as knowledge update only.")
        if result.get("knowledge_update"):
            print(f"Knowledge: {result['knowledge_update'][:120]}")
        return

    print(f"Routes ({len(result['routes'])}):")
    for r in result["routes"]:
        print(f"  → {r['recipient']}: {r['summary'][:100]}")

    if result.get("knowledge_update"):
        print(f"\nKnowledge update: {result['knowledge_update'][:120]}...")

    if result.get("summary_differs"):
        print("\n[!] Summaries differ from original. Please review.")

    print("\nConfirm sending? (y/n): ", end="")
    choice = input().strip().lower()
    if choice == "y":
        route_ids = [r["route_id"] for r in result["routes"]]
        count = router.confirm_routes(user_name, route_ids)
        print(f"[OK] {count} routes confirmed and sent.")
        try:
            emb = llm.get_embedding(content)
            sender = db.get_user_by_name(user_name)
            if sender:
                db.add_knowledge(
                    content=f"[Routed message from {user_name}] Intent: {result['intent']}. {content}",
                    submitter_id=sender[0],
                    source_type="message_metadata",
                    source_message_id=result["message_id"],
                    embedding=emb,
                )
        except Exception:
            pass
    else:
        print("[!] Discarded.")


def cmd_ask(user_name, question, is_sim=None):
    """RAG query with LLM-analyzed contact suggestions.

    is_sim: if provided, called as is_sim(user, recipient) to enter
    private chat instead of private_chat.run_with_recipient (used by simulator).
    """
    print_sep()
    print(f"[ASK] {user_name}: {question}")
    print("Searching knowledge base...")

    try:
        result = rag.answer_question(question, user_name)
    except Exception as e:
        print(f"[ERROR] LLM call failed: {e}")
        return

    if result["found"]:
        print_sep()
        print(f"Answer (confidence: {result['confidence']}):")
        print(result["answer"])
        if result.get("missing_info"):
            print(f"\nMissing: {result['missing_info']}")
        if result.get("entries"):
            print(f"\nBased on {len(result['entries'])} knowledge entries.")

        suggested = result.get("suggested_contacts", [])
        if suggested or result.get("missing_info"):
            print()
            if suggested:
                names = [c.get("name", c) if isinstance(c, dict) else c for c in suggested]
                print(f"Suggested contacts: {', '.join(names)}")
            _enter_contact_selection(user_name, suggested, question, is_sim)
    else:
        print(result.get("message", "No results found."))
        print("\nAnalyzing who might have this information...")
        try:
            team = db.get_users()
            llm_result = llm.suggest_contacts_for_missing_knowledge(question, user_name, team)
            print(f"\n{llm_result['suggestion']}")
            contacts = llm_result.get("suggested_contacts", [])
            if contacts:
                _enter_contact_selection(user_name, contacts, question, is_sim)
            else:
                print("No relevant contacts identified.")
        except Exception as e:
            print(f"[ERROR] {e}")


def _enter_contact_selection(current_user_name, contacts, question, is_sim=None):
    """Show LLM-analyzed contact list. User picks one → private chat → return to list.
    Already-contacted people are marked with [已联系].

    is_sim: if provided, called as is_sim(user, recipient) to enter
    private chat instead of private_chat.run_with_recipient (used by simulator).
    """
    current_user = db.get_user_by_name(current_user_name)
    if not current_user:
        return

    # Normalize: contacts may be dicts {name, reason} or strings
    normalized = []
    for c in contacts:
        if isinstance(c, dict):
            normalized.append({"name": c.get("name", ""), "reason": c.get("reason", "")})
        elif isinstance(c, str):
            normalized.append({"name": c, "reason": ""})

    contacted = set()

    while True:
        # Resolve names to actual users
        valid = []
        for c in normalized:
            name = c["name"]
            if not name:
                continue
            recipient = db.get_user_by_name(name)
            if recipient:
                valid.append((c, recipient))

        if not valid:
            print("  没有可用的联系人。")
            break

        print(f"\n  可能了解相关信息的人（由 LLM 分析）:")
        for i, (c, recipient) in enumerate(valid):
            marker = " [已联系]" if c["name"] in contacted else ""
            reason = f" — {c['reason']}" if c["reason"] else ""
            print(f"  [{i+1}] {c['name']}{reason}{marker}")

        print(f"  [0] 返回")

        choice = input("\n选择联系人（输入序号）> ").strip()

        if choice == "0":
            break

        try:
            idx = int(choice) - 1
            if 0 <= idx < len(valid):
                c, recipient = valid[idx]
                print(f"\n进入与 {c['name']} 的私聊...")
                if is_sim:
                    from simulator.private_sim import sim_private_chat
                    sim_private_chat(current_user, recipient)
                else:
                    private_chat.run_with_recipient(current_user, recipient)
                contacted.add(c["name"])
                print(f"\n已返回联系人列表。")
            else:
                print("无效选择。")
        except ValueError:
            print("无效输入。")


def cmd_commit(user_name, content):
    """Submit knowledge directly."""
    print_sep()
    try:
        result = rag.store_knowledge(content, user_name)
    except Exception as e:
        print(f"[ERROR] {e}")
        return
    if "error" in result:
        print(f"[ERROR] {result['error']}")
        return
    print(f"[OK] Knowledge committed (ID: {result['knowledge_id']})")


def cmd_inbox(user_name):
    """Show pending messages."""
    print_sep()
    user = db.get_user_by_name(user_name)
    pending = db.get_pending_routes(user[0])
    if not pending:
        print("Inbox is empty.")
        return
    print(f"Inbox ({len(pending)} pending):")
    print_sep()
    for r in pending:
        route_id, msg_id, summary, status, created_at, original, sender = r
        print(f"  Route #{route_id} | From: {sender} | {created_at[:19]}")
        print(f"  Original: {original[:100]}...")
        print(f"  Summary:  {summary[:100]}...")
        print_sep()


def cmd_kb():
    """List recent knowledge entries."""
    print_sep()
    entries = db.get_all_knowledge(20)
    if not entries:
        print("Knowledge base is empty.")
        return
    print(f"Knowledge base ({len(entries)} entries):")
    print_sep()
    for e in entries:
        kid, content, stype, created, submitter = e
        print(f"  [#{kid}] [{stype}] by {submitter} | {created[:19]}")
        print(f"  {content[:120]}")
        print_sep()


def cmd_users():
    """List all project members."""
    print_sep()
    users = db.get_users()
    print(f"Project members ({len(users)}):")
    print_sep()
    for u in users:
        admin_mark = " [管理员]" if db.is_admin(u[0]) else ""
        print(f"  [{u[0]}] {u[1]} ({u[2]}){admin_mark}")
    print_sep()


def cmd_conversations(user_name):
    """List conversations for a user."""
    user = db.get_user_by_name(user_name)
    if not user:
        return
    convs = db.get_conversations_for_user(user[0])
    if not convs:
        print("No conversations yet.")
        return
    print(f"Conversations ({len(convs)}):")
    for c in convs:
        ct = db.get_conversation_chat_type(c[0]) or "?"
        print(f"  [#{c[0]}] [{ct}] {c[1]} | {c[2][:19]}")


def cmd_conversation(user_name, conv_id):
    """View a conversation."""
    conv = db.get_conversation(conv_id)
    if not conv:
        print(f"Conversation #{conv_id} not found.")
        return
    ct = db.get_conversation_chat_type(conv_id) or "?"
    print(f"\nConversation #{conv_id} [{ct}]: {conv['topic']}")
    print(f"Participants: {', '.join(p[0] for p in conv['participants'])}")
    print_sep()
    for m in conv["messages"]:
        print(f"  [{m[3]}] {m[1]}")
    print_sep()


def cmd_conversation_new(user_name, args_str):
    """Create a new conversation."""
    parts = args_str.split("@")
    topic = parts[0].strip()
    names = [p.strip() for p in parts[1:]]
    user = db.get_user_by_name(user_name)
    if not user:
        return
    pids = []
    for name in names:
        u = db.get_user_by_name(name)
        if u:
            pids.append(u[0])
        else:
            print(f"[WARN] User '{name}' not found.")
    if not pids:
        print("[!] No valid participants.")
        return
    cid = db.create_conversation(topic, user[0], pids)
    print(f"[OK] Conversation #{cid} created.")


def cmd_reply(user_name, conv_id, content):
    """Reply to a conversation."""
    user = db.get_user_by_name(user_name)
    if not user:
        return
    db.add_conversation_message(conv_id, user[0], content)
    print(f"[OK] Reply sent to #{conv_id}.")
