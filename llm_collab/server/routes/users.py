"""User management routes."""

from fastapi import APIRouter
import database as db

router = APIRouter(tags=["users"])


@router.get("/users")
def list_users():
    users = db.get_users()
    return {
        "users": [
            {"id": u[0], "name": u[1], "role": u[2], "is_admin": db.is_admin(u[0])}
            for u in users
        ]
    }


@router.get("/users/{name}")
def get_user(name: str):
    user = db.get_user_by_name(name)
    if not user:
        return {"error": f"User '{name}' not found."}
    return {
        "id": user[0],
        "name": user[1],
        "role": user[2],
        "is_admin": db.is_admin(user[0]),
    }
