"""Project management routes."""

from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
import database as db

router = APIRouter(tags=["projects"])


class CreateProjectBody(BaseModel):
    name: str
    description: str = ""


class SelectProjectBody(BaseModel):
    name: str


class SetupProjectBody(BaseModel):
    name: str
    description: str = ""
    admin_name: str = "导师"
    sim_enabled: bool = False
    characters: list[dict] = []


@router.get("/projects")
def list_projects():
    return {"projects": db.list_projects()}


@router.post("/projects")
def create_project(body: CreateProjectBody):
    ok = db.create_project(body.name, body.description)
    if not ok:
        return {"error": f"Project '{body.name}' already exists."}
    return {"status": "ok", "project": body.name}


@router.post("/projects/setup")
def setup_project(body: SetupProjectBody):
    result = db.setup_project(
        body.name, body.description, body.admin_name,
        body.sim_enabled, body.characters,
    )
    if result is None:
        return {"error": f"Project '{body.name}' already exists."}
    admin_user_id, admin_user_name = result
    # Create the group conversation
    conv_id = db.get_or_create_group_chat(body.name)
    return {
        "status": "ok",
        "project": body.name,
        "conversation_id": conv_id,
        "admin_user_id": admin_user_id,
        "admin_user_name": admin_user_name,
    }


@router.get("/projects/{name}/config")
def get_project_config(name: str):
    # Need to switch to the project first to read its config
    db.set_project(name)
    if not db.get_users():
        return {"error": "Project not found or not initialized."}
    admin = db.get_admin()
    sim_enabled = db.get_project_config_int("sim_enabled", 0)
    return {
        "sim_enabled": bool(sim_enabled),
        "admin_user_id": admin[0] if admin else None,
        "admin_user_name": admin[1] if admin else None,
    }


@router.post("/projects/select")
def select_project(body: SelectProjectBody):
    db.set_project(body.name)
    db.init_db()
    return {"status": "ok", "project": body.name}
