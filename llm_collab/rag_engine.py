"""RAG Engine: knowledge storage, retrieval, and question answering."""

import numpy as np
import database as db
import llm_client as llm


def store_knowledge(content, submitter_name, source_type="direct_submit", source_message_id=None):
    """Store knowledge with embedding."""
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


def cosine_similarity(a, b):
    """Cosine similarity between two vectors."""
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8)


def retrieve(query_text, top_k=5, threshold=0.3):
    """Retrieve top_k most relevant knowledge entries for a query."""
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
    """Full RAG pipeline: retrieve relevant knowledge, then answer.
    If no relevant knowledge is found, return suggestions for communication channels.
    """
    entries = retrieve(question)

    if not entries:
        return {
            "found": False,
            "entries": [],
            "answer": None,
            "confidence": None,
            "message": "No relevant knowledge found in the database.",
        }

    # Format entries for the LLM
    formatted = [(e[0], e[1], e[3], e[5]) for e in entries]  # id, content, source_type, submitter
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


def sync_conversation_to_knowledge(conversation_id, requester_name):
    """Sync a conversation's content to the knowledge base."""
    conv = db.get_conversation(conversation_id)
    if not conv:
        return {"error": "Conversation not found."}

    messages = conv.get("messages", [])
    if not messages:
        return {"error": "No messages in conversation."}

    user = db.get_user_by_name(requester_name)
    if not user:
        return {"error": f"User '{requester_name}' not found."}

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
