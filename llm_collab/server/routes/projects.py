"""Project management routes."""

from fastapi import APIRouter
from pydantic import BaseModel
import database as db

router = APIRouter(tags=["projects"])


class CreateProjectBody(BaseModel):
    name: str
    description: str = ""


class SelectProjectBody(BaseModel):
    name: str


@router.get("/projects")
def list_projects():
    return {"projects": db.list_projects()}


@router.post("/projects")
def create_project(body: CreateProjectBody):
    ok = db.create_project(body.name, body.description)
    if not ok:
        return {"error": f"Project '{body.name}' already exists."}
    return {"status": "ok", "project": body.name}


@router.post("/projects/select")
def select_project(body: SelectProjectBody):
    db.set_project(body.name)
    db.init_db()
    db.seed_users()
    db.init_project_config()
    return {"status": "ok", "project": body.name}
