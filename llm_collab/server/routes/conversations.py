"""Conversation management routes."""

from fastapi import APIRouter
from pydantic import BaseModel
import database as db

router = APIRouter(tags=["conversations"])


class SendMessageBody(BaseModel):
    sender_id: int
    content: str


class PrivateChatBody(BaseModel):
    user_a_id: int
    user_b_id: int


class LLMChatBody(BaseModel):
    user_id: int


@router.get("/conversations")
def list_conversations(user_id: int):
    convs = db.get_conversations_for_user(user_id)
    result = []
    seen_group = False
    for c in convs:
        cid, topic, created_at = c
        ct = db.get_conversation_chat_type(cid) or "private"
        if ct == "group":
            if seen_group:
                continue
            seen_group = True
        result.append({
            "id": cid,
            "topic": topic,
            "created_at": created_at,
            "chat_type": ct,
        })
    return {"conversations": result}


@router.get("/conversations/{conv_id}")
def get_conversation(conv_id: int):
    conv = db.get_conversation(conv_id)
    if not conv:
        return {"error": "Conversation not found."}
    ct = db.get_conversation_chat_type(conv_id) or "private"
    return {
        "id": conv["id"],
        "topic": conv["topic"],
        "created_by": conv["created_by"],
        "created_at": conv["created_at"],
        "chat_type": ct,
        "participants": [{"name": p[0], "role": p[1]} for p in conv["participants"]],
        "messages": [
            {"id": m[0], "content": m[1], "created_at": m[2], "sender_id": m[3], "sender_name": m[4]}
            for m in conv["messages"]
        ],
    }


@router.get("/conversations/{conv_id}/messages")
def get_messages(conv_id: int):
    msgs = db.get_conversation_messages(conv_id)
    return {
        "messages": [
            {"id": m[0], "content": m[1], "created_at": m[2], "sender_id": m[3], "sender_name": m[4]}
            for m in msgs
        ]
    }


@router.post("/conversations/{conv_id}/messages")
def send_message(conv_id: int, body: SendMessageBody):
    mid = db.add_conversation_message(conv_id, body.sender_id, body.content)
    return {"status": "ok", "message_id": mid}


@router.post("/conversations/group")
def get_or_create_group():
    cid = db.get_or_create_group_chat(db.get_active_project())
    return {"conversation_id": cid}


@router.post("/conversations/private")
def get_or_create_private(body: PrivateChatBody):
    cid = db.get_or_create_private_chat(body.user_a_id, body.user_b_id)
    return {"conversation_id": cid}


@router.post("/conversations/llm")
def get_or_create_llm(body: LLMChatBody):
    cid = db.get_or_create_llm_chat(body.user_id)
    return {"conversation_id": cid}
