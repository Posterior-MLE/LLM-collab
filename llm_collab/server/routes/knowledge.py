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
        person_count = graph_rag.build_person_graph()
        ec = db.get_entity_count()
        rc = db.get_relation_count()
        return {
            "status": "ok",
            "indexed": indexed,
            "communities": comm_count,
            "person_entities": person_count,
            "entities": ec,
            "relations": rc,
        }
    except Exception as e:
        return {"error": str(e)}


@router.get("/graph/person/{name}")
def get_person_graph(name: str):
    """Return a person's complete graph neighborhood."""
    try:
        person_map = db.get_person_map_by_name(name)
        user = db.get_user_by_name(name)

        responsibilities = db.get_person_responsibilities(name)
        typed_relations = db.get_typed_relations(name)
        neighbors = db.get_neighbor_entities(name)
        communities = db.get_communities_for_entity(name)

        # Recent knowledge entries for this person entity
        knowledge_entries = []
        try:
            conn = db.get_conn()
            c = conn.cursor()
            c.execute(
                """SELECT ke.id, ke.content, ke.source_type, ke.created_at
                   FROM knowledge_entries ke
                   JOIN knowledge_entities kent ON ke.id = kent.knowledge_id
                   WHERE kent.entity_name = ? AND kent.entity_type = 'person'
                   ORDER BY ke.created_at DESC LIMIT 20""",
                (name,),
            )
            knowledge_rows = c.fetchall()
            conn.close()
            knowledge_entries = [
                {"id": r[0], "content": r[1][:200], "source_type": r[2], "created_at": r[3]}
                for r in knowledge_rows
            ]
        except Exception:
            pass

        return {
            "person": name,
            "user_info": {
                "user_id": user[0] if user else (person_map["user_id"] if person_map else None),
                "role": user[2] if user else (person_map["role"] if person_map else ""),
                "is_character": person_map["is_character"] if person_map else False,
            } if (user or person_map) else None,
            "responsibilities": responsibilities,
            "typed_relations": [
                {"from": ea, "to": eb, "type": rt, "weight": w, "evidence": ev[:150], "source": st}
                for ea, eb, rt, w, ev, st in typed_relations
            ],
            "neighbors": [{"name": n, "co_occurrence": w} for n, w in neighbors[:20]],
            "communities": [
                {"label": c["label"], "summary": c["summary"],
                 "entity_count": len(c.get("entity_names", []))}
                for c in communities
            ],
            "recent_knowledge": knowledge_entries,
        }
    except Exception as e:
        return {"error": str(e)}
