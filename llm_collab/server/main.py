"""LLM-Collab API Server — FastAPI backend for the web frontend."""

import sys
import os
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import database as db

from .routes import projects, users, conversations, llm, simulator, knowledge

app = FastAPI(title="LLM-Collab API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def set_project_from_header(request: Request, call_next):
    project = request.headers.get("x-project")
    if project:
        try:
            db.set_project(unquote(project))
        except Exception:
            pass
    response = await call_next(request)
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"error": str(exc)})


app.include_router(projects.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(conversations.router, prefix="/api")
app.include_router(llm.router, prefix="/api")
app.include_router(simulator.router, prefix="/api")
app.include_router(knowledge.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok"}
