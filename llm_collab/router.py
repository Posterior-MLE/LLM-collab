"""Message routing logic. Coordinates LLM analysis, database storage, and user confirmation."""

import database as db
import llm_client as llm


def route_message(sender_name, content):
    """Route a message through the LLM center.
    Returns a dict describing what happened:
    - routes: list of (route_id, recipient_name, summary)
    - knowledge: knowledge update content or None
    - intent: detected intent
    - needs_confirmation: bool
    """
    sender = db.get_user_by_name(sender_name)
    if not sender:
        return {"error": f"User '{sender_name}' not found"}

    team = db.get_users()
    analysis = llm.analyze_message(sender_name, content, team)

    # Save original message
    msg_id = db.save_message(sender[0], content, msg_type="routed")

    # Create routes for recipients
    routes_pairs = []  # (recipient_id, summary)
    for r in analysis.get("recipients", []):
        recipient = db.get_user_by_name(r.get("name", ""))
        if not recipient:
            continue
        routes_pairs.append((recipient[0], r.get("summary", content)))

    # Save to DB and build route_info
    route_info = []
    if routes_pairs:
        saved_ids = db.save_routes(msg_id, routes_pairs)
        for i, (rid, summary) in enumerate(routes_pairs):
            rname = db.get_user_by_id(rid)[1]
            route_info.append({"route_id": saved_ids[i], "recipient": rname, "summary": summary})

    # Handle knowledge update
    knowledge_text = analysis.get("knowledge_update")
    if knowledge_text:
        db.add_knowledge(
            content=knowledge_text,
            submitter_id=sender[0],
            source_type="message",
            source_message_id=msg_id,
            embedding=llm.get_embedding(knowledge_text),
        )

    result = {
        "message_id": msg_id,
        "intent": analysis.get("intent", "unknown"),
        "summary_differs": analysis.get("needs_confirmation", False),
        "routes": route_info,
        "knowledge_update": knowledge_text,
    }
    return result


def confirm_routes(sender_name, route_ids):
    """Confirm pending routes. Returns number of confirmed routes."""
    sender = db.get_user_by_name(sender_name)
    if not sender:
        return 0
    count = 0
    for rid in route_ids:
        # Verify this route belongs to a message sent by this user
        conn = db.get_conn()
        c = conn.cursor()
        c.execute(
            """SELECT mr.id FROM message_routes mr
               JOIN messages m ON mr.message_id = m.id
               WHERE mr.id = ? AND m.sender_id = ? AND mr.status = 'pending_confirm'""",
            (rid, sender[0]),
        )
        if c.fetchone():
            db.confirm_route(rid)
            count += 1
        conn.close()
    return count

