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


def suggest_communication_channel(asker_name, question):
    """When knowledge is missing, suggest who to contact and optionally create a conversation."""
    asker = db.get_user_by_name(asker_name)
    if not asker:
        return {"error": f"User '{asker_name}' not found"}

    team = db.get_users()
    result = llm.suggest_contacts_for_missing_knowledge(question, asker_name, team)

    # Auto-create a conversation with suggested contacts
    suggested_names = [c.get("name", "") for c in result.get("suggested_contacts", [])]
    participant_ids = []
    for name in suggested_names:
        u = db.get_user_by_name(name)
        if u:
            participant_ids.append(u[0])

    conv_id = None
    if participant_ids:
        topic = f"Re: {question[:60]}"
        conv_id = db.create_conversation(topic, asker[0], participant_ids)
        # Add initial message
        initial_msg = f"[Auto-generated channel] {asker_name} is looking for information about: {question}"
        db.add_conversation_message(conv_id, asker[0], initial_msg)

    return {
        "analysis": result.get("suggestion", ""),
        "suggested_contacts": result.get("suggested_contacts", []),
        "recommended_action": result.get("recommended_action", ""),
        "conversation_id": conv_id,
    }
