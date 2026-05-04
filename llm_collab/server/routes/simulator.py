"""Simulator routes — group sim, private sim, agent execution."""

import os
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional

router = APIRouter(tags=["simulator"])


class GroupSimBody(BaseModel):
    history: list[dict]
    last_message: str
    admin_name: str = "管理员"


class PrivateSimBody(BaseModel):
    character_name: str
    persona: str
    history: list[dict]
    user_message: str
    admin_name: str = "管理员"


class AgentReportBody(BaseModel):
    character_name: str
    persona: str
    task: str
    result: str
    context: Optional[list[dict]] = None
    admin_name: str = "管理员"


class AgentExecuteBody(BaseModel):
    character_name: str
    task: str
    workspace: str = ""
    persona: str = ""
    context: Optional[list[dict]] = None


@router.post("/sim/group")
def group_simulate(body: GroupSimBody):
    from simulator.simulation import simulate_responses
    from simulator.characters import get_characters_from_config
    try:
        characters = get_characters_from_config()
        responses = simulate_responses(body.history, body.last_message, characters=characters, admin_name=body.admin_name)
        return {"responses": responses}
    except Exception as e:
        return {"error": str(e)}


@router.post("/sim/private")
def private_simulate(body: PrivateSimBody):
    from simulator.simulation import simulate_single_response
    try:
        response = simulate_single_response(
            body.character_name, body.persona, body.history, body.user_message,
            admin_name=body.admin_name,
        )
        return {"response": response}
    except Exception as e:
        return {"error": str(e)}


@router.post("/sim/agent-report")
def agent_report(body: AgentReportBody):
    from simulator.simulation import generate_agent_report
    try:
        report = generate_agent_report(
            body.character_name, body.persona, body.task, body.result,
            context=body.context, admin_name=body.admin_name,
        )
        return {"report": report}
    except Exception as e:
        return {"error": str(e)}


@router.post("/sim/agent-execute")
def agent_execute(body: AgentExecuteBody):
    """Start an agent task in the background. Returns immediately.
    Poll GET /sim/agent-status/{name} for live progress."""
    from simulator.agent_executor import get_executor
    try:
        executor = get_executor()
        if body.workspace:
            executor.set_workspace(body.workspace)
        executor.execute_task_async(
            body.character_name, body.task,
            persona=body.persona,
            context=body.context,
        )
        return {"status": "started", "character_name": body.character_name}
    except Exception as e:
        return {"error": str(e)}


@router.get("/sim/agent-status/{character_name}")
def agent_status(character_name: str):
    """Get the live execution state for a character's agent task.
    Returns session messages (user prompts, assistant replies, tool calls, tool results)."""
    from simulator.agent_executor import get_executor
    try:
        state = get_executor().get_task_state(character_name)
        if state is None:
            return {"status": "not_found", "messages": []}
        return state
    except Exception as e:
        return {"error": str(e)}


@router.get("/sim/characters")
def get_characters():
    from simulator.characters import CHARACTERS, OTHER_MEMBERS, get_characters_from_config
    config_chars = get_characters_from_config()
    if config_chars is not None:
        # Convert list to dict keyed by name for backward compat
        chars_dict = {}
        members = []
        for c in config_chars:
            chars_dict[c["name"]] = {"role": c["role"], "persona": c["persona"]}
            members.append(c["name"])
        return {"characters": chars_dict, "members": members, "sim_enabled": True}
    return {"characters": {}, "members": [], "sim_enabled": False}


@router.post("/sim/set-workspace")
def set_workspace(workspace: str):
    from simulator.agent_executor import get_executor
    try:
        get_executor().set_workspace(workspace)
        return {"status": "ok", "workspace": workspace}
    except Exception as e:
        return {"error": str(e)}
