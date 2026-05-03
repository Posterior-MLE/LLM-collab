"""RAG Engine: knowledge storage, retrieval, and question answering.
Supports two modes via project_config.rag_mode:
  - "graph" (default): vector retrieval + knowledge graph for contact recommendation
  - "vector": embedding + cosine similarity only
"""

import numpy as np
import database as db
import llm_client as llm


def _use_graph():
    val = db.get_project_config("rag_mode", "graph")
    return val == "graph"


def cosine_similarity(a, b):
    """Cosine similarity between two vectors."""
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8)


# ── Vector mode internals ──

def _store_vector(content, submitter_name, source_type="direct_submit", source_message_id=None):
    """Store knowledge with embedding (original vector-only path)."""
    user = db.get_user_by_name(submitter_name)
    if not user:
        return {"error": f"User '{submitter_name}' not found"}

    embedding = llm.get_embedding(content)
    kid = db.add_knowledge(
        content=content,
        submitter_id=user[0],
        source_type=source_type,
        source_message_id=source_message_id,
        embedding=embedding,
    )
    return {"knowledge_id": kid, "message": "Knowledge stored successfully."}


def _answer_vector(question, user_name):
    """Answer using vector retrieval only."""
    entries = retrieve(question)

    if not entries:
        return {
            "found": False,
            "entries": [],
            "answer": None,
            "confidence": None,
            "message": "No relevant knowledge found in the database.",
        }

    formatted = [(e[0], e[1], e[3], e[5]) for e in entries]
    team = db.get_users()
    result = llm.answer_query(question, user_name, formatted, team_members=team)

    return {
        "found": True,
        "entries": [{"id": f[0], "content": f[1], "source": f[3]} for f in formatted],
        "answer": result.get("answer", ""),
        "confidence": result.get("confidence", "medium"),
        "missing_info": result.get("missing_info"),
        "suggested_contacts": result.get("suggested_contacts", []),
    }


# ── Public API (mode-dispatching) ──

def store_knowledge(content, submitter_name, source_type="direct_submit", source_message_id=None):
    """Store knowledge. In graph mode, also extracts entities and updates the graph."""
    result = _store_vector(content, submitter_name, source_type, source_message_id)

    if _use_graph() and "knowledge_id" in result:
        try:
            from . import graph_rag
            graph_rag.index_knowledge(result["knowledge_id"], content, submitter_name)
        except ImportError:
            import graph_rag
            graph_rag.index_knowledge(result["knowledge_id"], content, submitter_name)

    return result


def retrieve(query_text, top_k=5, threshold=0.3):
    """Retrieve top_k most relevant knowledge entries for a query (vector search)."""
    query_emb = llm.get_embedding(query_text)
    entries = db.get_all_knowledge_with_embeddings()

    if not entries:
        return []

    scored = []
    for entry in entries:
        kid, content, emb_blob, source_type, created_at, submitter = entry
        if emb_blob is None:
            continue
        stored_emb = np.frombuffer(emb_blob, dtype=np.float32)
        sim = cosine_similarity(query_emb, stored_emb)
        if sim >= threshold:
            scored.append((sim, entry))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [s[1] for s in scored[:top_k]]


def answer_question(question, user_name):
    """Answer a question using the current RAG mode.
    In graph mode, contact recommendations are evidence-based from the knowledge graph.
    """
    if _use_graph():
        try:
            from . import graph_rag
        except ImportError:
            import graph_rag
        return graph_rag.graph_answer_question(question, user_name)

    return _answer_vector(question, user_name)


def sync_conversation_to_knowledge(conversation_id, requester_name):
    """Sync a conversation's content to the knowledge base.

    Vector mode: LLM summarizes the whole conversation → store summary.
    Graph mode: iterate each unsynced message, LLM judges if it contains
                knowledge, stores the original text if yes.
    """
    conv = db.get_conversation(conversation_id)
    if not conv:
        return {"error": "Conversation not found."}

    user = db.get_user_by_name(requester_name)
    if not user:
        return {"error": f"User '{requester_name}' not found."}

    if _use_graph():
        return _sync_graph(conversation_id, user)
    else:
        return _sync_vector(conv, user)


def _sync_vector(conv, user):
    """Original summarise-then-store sync."""
    messages = conv.get("messages", [])
    if not messages:
        return {"error": "No messages in conversation."}

    summary = llm.summarize_conversation(messages)
    embedding = llm.get_embedding(summary)

    kid = db.add_knowledge(
        content=summary,
        submitter_id=user[0],
        source_type="conversation_sync",
        source_message_id=None,
        embedding=embedding,
    )

    return {
        "knowledge_id": kid,
        "summary": summary,
        "message": "Conversation synced to knowledge base.",
    }


def _sync_graph(conversation_id, user):
    """Per-message sync: judge each unsynced message with conversation context,
    store the original text if it contains knowledge."""
    msgs = db.get_unsynced_conversation_messages(conversation_id)
    if not msgs:
        return {"message": "No new messages to sync."}

    # Build context: all messages in this conversation, for disambiguation
    all_msgs = db.get_conversation_messages(conversation_id)
    full_context = [{"name": m[3], "message": m[1]} for m in (all_msgs or [])]

    project_name = getattr(db, "_active_project", None)

    stored = 0
    skipped = 0
    errors = []

    for msg_id, content, sender_id, sender_name in msgs:
        try:
            if llm.judge_knowledge_value(sender_name, content, context=full_context, project_name=project_name):
                # Store the original message text directly
                embedding = llm.get_embedding(content)
                kid = db.add_knowledge(
                    content=content,
                    submitter_id=sender_id,
                    source_type="conversation_sync",
                    source_message_id=msg_id,
                    embedding=embedding,
                )

                # Graph index if in graph mode
                try:
                    from . import graph_rag
                except ImportError:
                    import graph_rag
                graph_rag.index_knowledge(kid, content, sender_name)

                stored += 1
            else:
                skipped += 1

            # Always mark as synced so we don't re-process
            db.mark_conversation_message_synced(msg_id)

        except Exception as e:
            errors.append(f"{sender_name}: {str(e)[:80]}")

    result = {"message": f"Synced: {stored} stored, {skipped} skipped."}
    if errors:
        result["message"] += f" ({len(errors)} errors)"
        result["errors"] = errors
    return result
