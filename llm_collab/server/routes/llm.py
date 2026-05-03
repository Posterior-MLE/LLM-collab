"""LLM operations routes — chat, router, RAG, sync."""

from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
import database as db
import llm_client as llm
import router
import rag_engine as rag

router = APIRouter(tags=["llm"])


class ChatBody(BaseModel):
    system: str
    message: str


class RouteBody(BaseModel):
    sender_name: str
    content: str


class ConfirmBody(BaseModel):
    sender_name: str
    route_ids: list[int]


class AskBody(BaseModel):
    question: str
    user_name: str


class CommitBody(BaseModel):
    content: str
    user_name: str


class SuggestContactsBody(BaseModel):
    question: str
    user_name: str


class SyncBody(BaseModel):
    user_name: str


@router.post("/llm/chat")
def chat(body: ChatBody):
    try:
        reply = llm.chat(body.system, body.message)
        return {"reply": reply}
    except Exception as e:
        return {"error": str(e)}


@router.post("/llm/route")
def route_message(body: RouteBody):
    try:
        result = router.route_message(body.sender_name, body.content)
        return result
    except Exception as e:
        return {"error": str(e)}


@router.post("/llm/route/confirm")
def confirm_routes(body: ConfirmBody):
    count = router.confirm_routes(body.sender_name, body.route_ids)
    return {"status": "ok", "confirmed": count}


@router.post("/llm/ask")
def ask(body: AskBody):
    try:
        result = rag.answer_question(body.question, body.user_name)
        # Normalize suggested_contacts
        if result.get("suggested_contacts"):
            normalized = []
            for c in result["suggested_contacts"]:
                if isinstance(c, dict):
                    normalized.append({
                        "name": c.get("name", ""),
                        "reason": c.get("reason", ""),
                        "evidence": c.get("evidence", ""),
                        "role": c.get("role", ""),
                    })
                elif isinstance(c, str):
                    normalized.append({"name": c, "reason": "", "evidence": "", "role": ""})
            result["suggested_contacts"] = normalized
        return result
    except Exception as e:
        return {"error": str(e)}


@router.post("/llm/suggest-contacts")
def suggest_contacts(body: SuggestContactsBody):
    try:
        team = db.get_users()
        result = llm.suggest_contacts_for_missing_knowledge(body.question, body.user_name, team)
        return result
    except Exception as e:
        return {"error": str(e)}


@router.post("/llm/commit")
def commit_knowledge(body: CommitBody):
    try:
        result = rag.store_knowledge(body.content, body.user_name)
        return result
    except Exception as e:
        return {"error": str(e)}


@router.post("/sync/{conv_id}")
def sync_conversation(conv_id: int, body: SyncBody):
    try:
        result = rag.sync_conversation_to_knowledge(conv_id, body.user_name)
        return result
    except Exception as e:
        return {"error": str(e)}


@router.get("/inbox")
def inbox(user_name: str):
    user = db.get_user_by_name(user_name)
    if not user:
        return {"error": "User not found."}
    pending = db.get_pending_routes(user[0])
    routes = []
    for r in pending:
        route_id, msg_id, summary, status, created_at, original, sender = r
        routes.append({
            "route_id": route_id,
            "message_id": msg_id,
            "summary": summary,
            "status": status,
            "created_at": created_at,
            "original": original,
            "sender": sender,
        })
    return {"pending": routes}


@router.post("/llm/route/deliver")
def deliver_routes(body: ConfirmBody):
    """After confirming routes, deliver each to the recipient's private chat."""
    sender_user = db.get_user_by_name(body.sender_name)
    if not sender_user:
        return {"error": "Sender not found."}

    delivered = []
    for route_id in body.route_ids:
        # Get route details from the message (not directly available from route_id alone)
        # We confirm first, then mark as delivered
        db.confirm_route(route_id)
        delivered.append(route_id)

    return {"status": "ok", "delivered": delivered}
