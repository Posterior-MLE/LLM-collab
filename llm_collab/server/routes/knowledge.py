"""Knowledge & Graph routes."""

from fastapi import APIRouter
from pydantic import BaseModel
import database as db

router = APIRouter(tags=["knowledge"])


class ConfigSetBody(BaseModel):
    value: str


@router.get("/knowledge")
def list_knowledge(limit: int = 20):
    entries = db.get_all_knowledge(limit)
    return {
        "entries": [
            {"id": e[0], "content": e[1], "source_type": e[2],
             "created_at": e[3], "submitter": e[4]}
            for e in entries
        ]
    }


@router.get("/config/{key}")
def get_config(key: str):
    value = db.get_project_config(key)
    return {"key": key, "value": value}


@router.put("/config/{key}")
def set_config(key: str, body: ConfigSetBody):
    db.set_project_config(key, body.value)
    return {"status": "ok", "key": key, "value": body.value}


@router.get("/config")
def list_config():
    return {
        "rag_mode": db.get_project_config("rag_mode", "vector"),
        "auto_sync_count": db.get_project_config_int("auto_sync_count", 0),
    }


@router.get("/graph")
def graph_stats():
    try:
        ec = db.get_entity_count()
        rc = db.get_relation_count()
        cc = db.get_community_count()
        communities = []
        if cc > 0:
            import json
            for comm in db.get_all_communities():
                cid, label, entities_json, summary, contributors_json = comm
                try:
                    contribs = json.loads(contributors_json) if contributors_json else []
                except Exception:
                    contribs = []
                communities.append({
                    "id": cid, "label": label, "summary": summary or "",
                    "contributors": [c["name"] for c in contribs[:3]],
                })
        return {
            "entities": ec,
            "relations": rc,
            "communities": cc,
            "community_list": communities,
        }
    except Exception as e:
        return {"error": str(e)}


@router.post("/graph/build")
def build_graph():
    import graph_rag
    try:
        indexed = graph_rag.build_full_graph()
        comm_count = graph_rag.build_expertise_communities()
        ec = db.get_entity_count()
        rc = db.get_relation_count()
        return {
            "status": "ok",
            "indexed": indexed,
            "communities": comm_count,
            "entities": ec,
            "relations": rc,
        }
    except Exception as e:
        return {"error": str(e)}
