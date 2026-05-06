import sqlite3
import json
import numpy as np
import os
from datetime import datetime

_BASE_DIR = os.path.dirname(__file__)
_PROJECTS_DIR = os.path.join(_BASE_DIR, "projects")
_REGISTRY = os.path.join(_PROJECTS_DIR, "projects.json")
_active_project = None


def _ensure_projects_dir():
    os.makedirs(_PROJECTS_DIR, exist_ok=True)


def _load_registry():
    _ensure_projects_dir()
    if not os.path.exists(_REGISTRY):
        # Migrate old collab.db if it exists
        old_db = os.path.join(_BASE_DIR, "collab.db")
        if os.path.exists(old_db):
            default = {"name": "default", "created_at": datetime.now().isoformat(), "description": "Auto-migrated project"}
            _save_registry([default])
            os.rename(old_db, os.path.join(_PROJECTS_DIR, "default.db"))
            return [default]
        return []
    with open(_REGISTRY, "r") as f:
        return json.load(f)


def _save_registry(registry):
    _ensure_projects_dir()
    with open(_REGISTRY, "w") as f:
        json.dump(registry, f, indent=2, ensure_ascii=False)


def list_projects():
    """Return list of {name, created_at, description} dicts."""
    return _load_registry()


def create_project(name, description=""):
    """Create a new project DB and register it. Does NOT seed users — call seed_users() separately."""
    registry = _load_registry()
    for p in registry:
        if p["name"] == name:
            return False  # already exists
    registry.append({
        "name": name,
        "created_at": datetime.now().isoformat(),
        "description": description,
    })
    _save_registry(registry)
    set_project(name)
    init_db()
    return True


def setup_project(name, description, admin_name, sim_enabled, characters):
    """Create a project with full setup in one call.

    Args:
        name: project name
        description: optional description
        admin_name: name of the admin user
        sim_enabled: bool, whether simulator mode is enabled
        characters: list of {name, role, persona, enabled} dicts

    Returns:
        (admin_user_id, admin_user_name)
    """
    if not create_project(name, description):
        return None  # project already exists

    admin_user_id = add_user(admin_name, "Admin")
    if not admin_user_id:
        raise RuntimeError(f"Failed to create admin user '{admin_name}'")

    char_configs = []
    if sim_enabled:
        for ch in characters:
            if ch.get("enabled", True):
                uid = add_user(ch["name"], ch["role"])
                if uid:
                    char_configs.append({
                        "name": ch["name"],
                        "role": ch["role"],
                        "persona": ch.get("persona", ""),
                    })

    init_project_config(
        admin_user_id=admin_user_id,
        sim_enabled=1 if sim_enabled else 0,
        characters_json=json.dumps(char_configs, ensure_ascii=False) if char_configs else None,
    )

    return admin_user_id, admin_name


def set_project(name):
    """Switch active project DB."""
    global _active_project
    _active_project = name


def _get_db_path():
    if not _active_project:
        raise RuntimeError("No project selected. Call set_project() or create_project() first.")
    return os.path.join(_PROJECTS_DIR, f"{_active_project}.db")


def get_conn():
    return sqlite3.connect(_get_db_path())

def get_active_project():
    return _active_project


def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            role TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            msg_type TEXT NOT NULL DEFAULT 'routed',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (sender_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS message_routes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id INTEGER NOT NULL,
            recipient_id INTEGER NOT NULL,
            summarized_content TEXT,
            status TEXT DEFAULT 'pending_confirm',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (message_id) REFERENCES messages(id),
            FOREIGN KEY (recipient_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS knowledge_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            source_type TEXT NOT NULL,
            source_message_id INTEGER,
            submitter_id INTEGER NOT NULL,
            embedding BLOB,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (source_message_id) REFERENCES messages(id),
            FOREIGN KEY (submitter_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            created_by INTEGER NOT NULL,
            chat_type TEXT DEFAULT 'private',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (created_by) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS conversation_participants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            FOREIGN KEY (conversation_id) REFERENCES conversations(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS conversation_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            sender_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            synced INTEGER DEFAULT 0,
            FOREIGN KEY (conversation_id) REFERENCES conversations(id),
            FOREIGN KEY (sender_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS project_config (
            key TEXT PRIMARY KEY,
            value TEXT
        );

        CREATE TABLE IF NOT EXISTS knowledge_entities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            knowledge_id INTEGER NOT NULL,
            entity_name TEXT NOT NULL,
            entity_type TEXT,
            submitter_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (knowledge_id) REFERENCES knowledge_entries(id),
            FOREIGN KEY (submitter_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS entity_relations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_a TEXT NOT NULL,
            entity_b TEXT NOT NULL,
            co_occurrence_count INTEGER DEFAULT 1,
            UNIQUE(entity_a, entity_b)
        );

        CREATE TABLE IF NOT EXISTS expertise_communities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            label TEXT,
            entity_names TEXT,
            summary TEXT,
            key_contributors TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS typed_entity_relations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_a TEXT NOT NULL,
            entity_b TEXT NOT NULL,
            relation_type TEXT NOT NULL,
            weight REAL DEFAULT 1.0,
            evidence TEXT DEFAULT '',
            source_type TEXT NOT NULL DEFAULT 'knowledge_extraction',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS person_entity_map (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_name TEXT NOT NULL UNIQUE,
            user_id INTEGER,
            role TEXT DEFAULT '',
            is_character INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
    """)
    # Migration: add chat_type to existing tables if missing
    try:
        c.execute("ALTER TABLE conversations ADD COLUMN chat_type TEXT DEFAULT 'private'")
    except:
        pass
    # Migration: add synced flag to conversation_messages
    try:
        c.execute("ALTER TABLE conversation_messages ADD COLUMN synced INTEGER DEFAULT 0")
    except:
        pass
    # Migration: typed_entity_relations table
    try:
        c.execute("""
            CREATE TABLE IF NOT EXISTS typed_entity_relations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_a TEXT NOT NULL,
                entity_b TEXT NOT NULL,
                relation_type TEXT NOT NULL,
                weight REAL DEFAULT 1.0,
                evidence TEXT DEFAULT '',
                source_type TEXT NOT NULL DEFAULT 'knowledge_extraction',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
    except:
        pass
    # Migration: person_entity_map table
    try:
        c.execute("""
            CREATE TABLE IF NOT EXISTS person_entity_map (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_name TEXT NOT NULL UNIQUE,
                user_id INTEGER,
                role TEXT DEFAULT '',
                is_character INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
    except:
        pass
    conn.commit()
    conn.close()


def seed_users(users=None):
    """Seed users into the project DB.

    Args:
        users: optional list of {name, role} dicts. If None, uses default 4 users
               (导师, 老组员A/B/C) for backward compatibility.
    """
    if users is None:
        users = [
            {"name": "导师", "role": "Advisor"},
            {"name": "老组员A", "role": "Senior Member A"},
            {"name": "老组员B", "role": "Senior Member B"},
            {"name": "新组员C", "role": "Junior Member C"},
        ]
    conn = get_conn()
    c = conn.cursor()
    for u in users:
        c.execute("INSERT OR IGNORE INTO users (name, role) VALUES (?, ?)", (u["name"], u["role"]))
    conn.commit()
    conn.close()


# ── User CRUD ──

def get_users():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, name, role FROM users ORDER BY id")
    rows = c.fetchall()
    conn.close()
    return rows


def get_user_by_name(name):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, name, role FROM users WHERE name = ?", (name,))
    row = c.fetchone()
    conn.close()
    return row


def get_user_by_id(user_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, name, role FROM users WHERE id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row


def add_user(name, role):
    conn = get_conn()
    c = conn.cursor()
    try:
        c.execute("INSERT INTO users (name, role) VALUES (?, ?)", (name, role))
        conn.commit()
        uid = c.lastrowid
        conn.close()
        return uid
    except sqlite3.IntegrityError:
        conn.close()
        return None


# ── Message CRUD ──

def save_message(sender_id, content, msg_type="routed"):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO messages (sender_id, content, msg_type) VALUES (?, ?, ?)",
        (sender_id, content, msg_type),
    )
    conn.commit()
    mid = c.lastrowid
    conn.close()
    return mid


def get_messages_by_user(user_id, limit=20):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT m.id, m.content, m.msg_type, m.created_at,
                  (SELECT name FROM users WHERE id = m.sender_id) as sender_name
           FROM messages m WHERE m.sender_id = ?
           ORDER BY m.created_at DESC LIMIT ?""",
        (user_id, limit),
    )
    rows = c.fetchall()
    conn.close()
    return rows


# ── Routes ──

def save_routes(message_id, routes):
    """routes: list of (recipient_id, summarized_content)"""
    conn = get_conn()
    c = conn.cursor()
    ids = []
    for rid, summary in routes:
        c.execute(
            "INSERT INTO message_routes (message_id, recipient_id, summarized_content, status) VALUES (?, ?, ?, 'pending_confirm')",
            (message_id, rid, summary),
        )
        ids.append(c.lastrowid)
    conn.commit()
    conn.close()
    return ids


def get_pending_routes(user_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT mr.id, mr.message_id, mr.summarized_content, mr.status, mr.created_at,
                  m.content as original_content,
                  (SELECT name FROM users WHERE id = m.sender_id) as sender_name
           FROM message_routes mr
           JOIN messages m ON mr.message_id = m.id
           WHERE mr.recipient_id = ? AND mr.status = 'pending_confirm'
           ORDER BY mr.created_at DESC""",
        (user_id,),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def confirm_route(route_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE message_routes SET status = 'sent' WHERE id = ?", (route_id,))
    conn.commit()
    conn.close()


def mark_route_read(route_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE message_routes SET status = 'read' WHERE id = ?", (route_id,))
    conn.commit()
    conn.close()


def get_sent_routes_for_message(message_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT mr.id, mr.recipient_id, mr.summarized_content, mr.status,
                  (SELECT name FROM users WHERE id = mr.recipient_id) as recipient_name
           FROM message_routes mr WHERE mr.message_id = ?""",
        (message_id,),
    )
    rows = c.fetchall()
    conn.close()
    return rows


# ── Knowledge ──

def add_knowledge(content, submitter_id, source_type, source_message_id=None, embedding=None):
    conn = get_conn()
    c = conn.cursor()
    emb_blob = None
    if embedding is not None:
        emb_blob = embedding.astype(np.float32).tobytes()
    c.execute(
        "INSERT INTO knowledge_entries (content, source_type, source_message_id, submitter_id, embedding) VALUES (?, ?, ?, ?, ?)",
        (content, source_type, source_message_id, submitter_id, emb_blob),
    )
    conn.commit()
    kid = c.lastrowid
    conn.close()
    return kid


def get_all_knowledge_with_embeddings():
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT ke.id, ke.content, ke.embedding, ke.source_type, ke.created_at,
                  (SELECT name FROM users WHERE id = ke.submitter_id) as submitter_name
           FROM knowledge_entries ke WHERE ke.embedding IS NOT NULL
           ORDER BY ke.created_at DESC"""
    )
    rows = c.fetchall()
    conn.close()
    return rows


def get_knowledge_by_id(kid):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, content, source_type, submitter_id, created_at FROM knowledge_entries WHERE id = ?", (kid,))
    row = c.fetchone()
    conn.close()
    return row


def get_all_knowledge(limit=50):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT ke.id, ke.content, ke.source_type, ke.created_at,
                  (SELECT name FROM users WHERE id = ke.submitter_id) as submitter_name
           FROM knowledge_entries ke ORDER BY ke.created_at DESC LIMIT ?""",
        (limit,),
    )
    rows = c.fetchall()
    conn.close()
    return rows


# ── Conversations ──

def create_conversation(topic, created_by, participant_ids, chat_type="private"):
    conn = get_conn()
    c = conn.cursor()
    c.execute("INSERT INTO conversations (topic, created_by, chat_type) VALUES (?, ?, ?)",
              (topic, created_by, chat_type))
    conv_id = c.lastrowid
    all_ids = set(participant_ids) | {created_by}
    for pid in all_ids:
        c.execute("INSERT INTO conversation_participants (conversation_id, user_id) VALUES (?, ?)", (conv_id, pid))
    conn.commit()
    conn.close()
    return conv_id


def get_or_create_group_chat(project_name):
    """Get or create the single group conversation for this project (chat_type='group')."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id FROM conversations WHERE chat_type = 'group' LIMIT 1")
    row = c.fetchone()
    if row:
        conn.close()
        return row[0]
    # Create group chat with all users
    c.execute("SELECT id FROM users ORDER BY id")
    all_ids = [r[0] for r in c.fetchall()]
    conn.close()
    admin = get_admin()
    return create_conversation(f"群聊 — {project_name}", admin[0], all_ids, chat_type="group")


def get_or_create_private_chat(user_a_id, user_b_id):
    """Get or create a private 1-on-1 conversation between two users."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""SELECT c.id FROM conversations c
                 JOIN conversation_participants cp1 ON c.id = cp1.conversation_id AND cp1.user_id = ?
                 JOIN conversation_participants cp2 ON c.id = cp2.conversation_id AND cp2.user_id = ?
                 WHERE c.chat_type = 'private'
                 AND (SELECT COUNT(*) FROM conversation_participants WHERE conversation_id = c.id) = 2
                 LIMIT 1""", (user_a_id, user_b_id))
    row = c.fetchone()
    if row:
        conn.close()
        return row[0]
    conn.close()
    ua = get_user_by_id(user_a_id)
    ub = get_user_by_id(user_b_id)
    return create_conversation(f"{ua[1]} ↔ {ub[1]}", user_a_id, [user_b_id], chat_type="private")


def get_or_create_llm_chat(user_id):
    """Get or create the LLM assistant conversation for a user (chat_type='llm')."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("""SELECT c.id FROM conversations c
                 JOIN conversation_participants cp ON c.id = cp.conversation_id AND cp.user_id = ?
                 WHERE c.chat_type = 'llm' LIMIT 1""", (user_id,))
    row = c.fetchone()
    if row:
        conn.close()
        return row[0]
    conn.close()
    user = get_user_by_id(user_id)
    return create_conversation(f"LLM 助手 — {user[1]}", user_id, [], chat_type="llm")


def get_conversation_chat_type(conv_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT chat_type FROM conversations WHERE id = ?", (conv_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None


def add_conversation_message(conversation_id, sender_id, content):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO conversation_messages (conversation_id, sender_id, content) VALUES (?, ?, ?)",
        (conversation_id, sender_id, content),
    )
    conn.commit()
    mid = c.lastrowid
    conn.close()
    return mid


def get_conversation(conv_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, topic, created_by, created_at FROM conversations WHERE id = ?", (conv_id,))
    conv = c.fetchone()
    if not conv:
        conn.close()
        return None
    c.execute(
        """SELECT cm.id, cm.content, cm.created_at, cm.sender_id,
                  (SELECT name FROM users WHERE id = cm.sender_id) as sender_name
           FROM conversation_messages cm WHERE cm.conversation_id = ?
           ORDER BY cm.created_at ASC""",
        (conv_id,),
    )
    msgs = c.fetchall()
    c.execute(
        """SELECT u.name, u.role FROM conversation_participants cp
           JOIN users u ON cp.user_id = u.id WHERE cp.conversation_id = ?""",
        (conv_id,),
    )
    participants = c.fetchall()
    conn.close()
    return {"id": conv[0], "topic": conv[1], "created_by": conv[2], "created_at": conv[3],
            "messages": msgs, "participants": participants}


def get_conversations_for_user(user_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT c.id, c.topic, c.created_at FROM conversations c
           JOIN conversation_participants cp ON c.id = cp.conversation_id
           WHERE cp.user_id = ? ORDER BY c.created_at DESC""",
        (user_id,),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def get_conversation_messages(conv_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT cm.id, cm.content, cm.created_at, cm.sender_id,
                  (SELECT name FROM users WHERE id = cm.sender_id) as sender_name
           FROM conversation_messages cm WHERE cm.conversation_id = ?
           ORDER BY cm.created_at ASC""",
        (conv_id,),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def get_conversation_message_count(conv_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM conversation_messages WHERE conversation_id = ?", (conv_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0


# ── Project Config ──

def get_project_config(key, default=None):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT value FROM project_config WHERE key = ?", (key,))
    row = c.fetchone()
    conn.close()
    if row:
        return row[0]
    return default


def set_project_config(key, value):
    conn = get_conn()
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO project_config (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()


def init_project_config(admin_user_id=None, sim_enabled=0, characters_json=None):
    """Initialize default project config.

    Args:
        admin_user_id: the admin user ID. If None, uses first user in DB.
        sim_enabled: 0 or 1, whether simulator mode is enabled.
        characters_json: JSON string of character configs for sim mode.
    """
    if admin_user_id is None:
        if get_admin() is None:
            users = get_users()
            if users:
                admin_user_id = users[0][0]
    if admin_user_id is not None:
        set_project_config("admin_user_id", admin_user_id)
    if get_project_config("auto_sync_count") is None:
        set_project_config("auto_sync_count", 0)
    if get_project_config("rag_mode") is None:
        set_project_config("rag_mode", "graph")
    if get_project_config("sim_enabled") is None:
        set_project_config("sim_enabled", sim_enabled)
    if characters_json is not None and get_project_config("characters_config") is None:
        set_project_config("characters_config", characters_json)


def get_admin():
    """Return admin user (id, name, role) or None."""
    uid = get_project_config("admin_user_id")
    if uid:
        return get_user_by_id(int(uid))
    return None


def is_admin(user_id):
    admin = get_admin()
    return admin is not None and admin[0] == user_id


# ── Graph RAG: Entities ──

def add_knowledge_entity(knowledge_id, entity_name, entity_type, submitter_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO knowledge_entities (knowledge_id, entity_name, entity_type, submitter_id) VALUES (?, ?, ?, ?)",
        (knowledge_id, entity_name, entity_type, submitter_id),
    )
    conn.commit()
    eid = c.lastrowid
    conn.close()
    return eid


def get_entities_for_knowledge(knowledge_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT id, entity_name, entity_type, submitter_id FROM knowledge_entities WHERE knowledge_id = ?",
        (knowledge_id,),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def get_all_entities():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT DISTINCT entity_name, entity_type FROM knowledge_entities ORDER BY entity_name")
    rows = c.fetchall()
    conn.close()
    return rows


def get_submitters_for_entity(entity_name):
    """Return list of (submitter_id, submitter_name, knowledge_id, knowledge_content) for an entity."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT ke.submitter_id, u.name, ke.knowledge_id, k.content
           FROM knowledge_entities ke
           JOIN users u ON ke.submitter_id = u.id
           JOIN knowledge_entries k ON ke.knowledge_id = k.id
           WHERE ke.entity_name = ?""",
        (entity_name,),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def get_knowledge_by_entity(entity_name):
    """Return knowledge entries tagged with a specific entity.
    Returns list of (knowledge_id, content, submitter_name)."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT k.id, k.content, u.name
           FROM knowledge_entries k
           JOIN knowledge_entities ke ON k.id = ke.knowledge_id
           JOIN users u ON ke.submitter_id = u.id
           WHERE ke.entity_name = ?
           ORDER BY k.created_at DESC""",
        (entity_name,),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def get_entity_count():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(DISTINCT entity_name) FROM knowledge_entities")
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0


# ── Graph RAG: Entity Relations ──

def upsert_entity_relation(entity_a, entity_b):
    """Increment co-occurrence count between two entities."""
    if entity_a == entity_b:
        return
    a, b = sorted([entity_a, entity_b])
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """INSERT INTO entity_relations (entity_a, entity_b, co_occurrence_count)
           VALUES (?, ?, 1)
           ON CONFLICT(entity_a, entity_b)
           DO UPDATE SET co_occurrence_count = co_occurrence_count + 1""",
        (a, b),
    )
    conn.commit()
    rid = c.lastrowid
    conn.close()
    return rid


def get_all_entity_relations():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT entity_a, entity_b, co_occurrence_count FROM entity_relations ORDER BY co_occurrence_count DESC")
    rows = c.fetchall()
    conn.close()
    return rows


def get_neighbor_entities(entity_name):
    """Return all entities connected to entity_name, with co-occurrence counts."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT entity_b, co_occurrence_count FROM entity_relations WHERE entity_a = ?
           UNION ALL
           SELECT entity_a, co_occurrence_count FROM entity_relations WHERE entity_b = ?""",
        (entity_name, entity_name),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def get_relation_count():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM entity_relations")
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0


# ── Graph RAG: Typed Entity Relations ──

def add_typed_relation(entity_a, entity_b, relation_type, weight=1.0, evidence="", source_type="knowledge_extraction"):
    """Insert a typed relationship between two entities."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """INSERT INTO typed_entity_relations (entity_a, entity_b, relation_type, weight, evidence, source_type)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (entity_a, entity_b, relation_type, weight, evidence, source_type),
    )
    conn.commit()
    rid = c.lastrowid
    conn.close()
    return rid


def get_typed_relations(entity_name, relation_type=None):
    """Get all typed relations involving entity_name, optionally filtered by relation_type."""
    conn = get_conn()
    c = conn.cursor()
    if relation_type:
        c.execute(
            """SELECT entity_a, entity_b, relation_type, weight, evidence, source_type
               FROM typed_entity_relations
               WHERE (entity_a = ? OR entity_b = ?) AND relation_type = ?
               ORDER BY weight DESC""",
            (entity_name, entity_name, relation_type),
        )
    else:
        c.execute(
            """SELECT entity_a, entity_b, relation_type, weight, evidence, source_type
               FROM typed_entity_relations
               WHERE entity_a = ? OR entity_b = ?
               ORDER BY relation_type, weight DESC""",
            (entity_name, entity_name),
        )
    rows = c.fetchall()
    conn.close()
    return rows


def get_entity_owners(entity_name):
    """Return people who are responsible_for this entity."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT entity_a, entity_b, weight, evidence, source_type
           FROM typed_entity_relations
           WHERE relation_type = 'responsible_for'
           AND (entity_a = ? OR entity_b = ?)
           ORDER BY weight DESC""",
        (entity_name, entity_name),
    )
    rows = c.fetchall()
    conn.close()
    results = []
    for ea, eb, weight, evidence, stype in rows:
        person = eb if ea == entity_name else ea
        results.append({"person": person, "entity": entity_name, "weight": weight, "evidence": evidence, "source_type": stype})
    return results


def get_person_responsibilities(person_name):
    """Return all entities this person is responsible_for or expert_in."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT entity_a, entity_b, relation_type, weight, evidence
           FROM typed_entity_relations
           WHERE (entity_a = ? OR entity_b = ?)
           AND relation_type IN ('responsible_for', 'expert_in')
           ORDER BY weight DESC""",
        (person_name, person_name),
    )
    rows = c.fetchall()
    conn.close()
    results = []
    for ea, eb, rtype, weight, evidence in rows:
        entity = eb if ea == person_name else ea
        results.append({"entity": entity, "relation_type": rtype, "weight": weight, "evidence": evidence})
    return results


# ── Graph RAG: Expertise Communities ──

def clear_communities():
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM expertise_communities")
    conn.commit()
    conn.close()


def add_community(label, entity_names, summary, key_contributors):
    conn = get_conn()
    c = conn.cursor()
    import json
    c.execute(
        "INSERT INTO expertise_communities (label, entity_names, summary, key_contributors) VALUES (?, ?, ?, ?)",
        (label, json.dumps(entity_names, ensure_ascii=False), summary, json.dumps(key_contributors, ensure_ascii=False)),
    )
    conn.commit()
    cid = c.lastrowid
    conn.close()
    return cid


def get_all_communities():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, label, entity_names, summary, key_contributors FROM expertise_communities ORDER BY id")
    rows = c.fetchall()
    conn.close()
    return rows


def get_communities_for_entity(entity_name):
    """Find communities that contain this entity."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, label, entity_names, summary, key_contributors FROM expertise_communities")
    rows = c.fetchall()
    conn.close()
    import json
    result = []
    for row in rows:
        entities = json.loads(row[2]) if row[2] else []
        if entity_name in entities:
            result.append({
                "id": row[0],
                "label": row[1],
                "entity_names": entities,
                "summary": row[3],
                "key_contributors": json.loads(row[4]) if row[4] else [],
            })
    return result


def get_community_count():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM expertise_communities")
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0


# ── Graph RAG: Person Entity Map ──

def get_person_entities():
    """Return all person-type entities from knowledge_entities."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT DISTINCT entity_name FROM knowledge_entities WHERE entity_type = 'person' ORDER BY entity_name"
    )
    rows = c.fetchall()
    conn.close()
    return [r[0] for r in rows]


def upsert_person_entity_map(entity_name, user_id=None, role="", is_character=0):
    """Insert or update a person → user mapping."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """INSERT INTO person_entity_map (entity_name, user_id, role, is_character)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(entity_name) DO UPDATE SET
           user_id = excluded.user_id,
           role = excluded.role,
           is_character = excluded.is_character""",
        (entity_name, user_id, role, is_character),
    )
    conn.commit()
    conn.close()


def get_person_map_by_name(entity_name):
    """Get person_entity_map entry for a given entity name."""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT entity_name, user_id, role, is_character FROM person_entity_map WHERE entity_name = ?",
        (entity_name,),
    )
    row = c.fetchone()
    conn.close()
    if row:
        return {"entity_name": row[0], "user_id": row[1], "role": row[2], "is_character": bool(row[3])}
    return None


def get_all_person_maps():
    """Return all person_entity_map entries."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT entity_name, user_id, role, is_character FROM person_entity_map ORDER BY entity_name")
    rows = c.fetchall()
    conn.close()
    return [{"entity_name": r[0], "user_id": r[1], "role": r[2], "is_character": bool(r[3])} for r in rows]


def get_project_config_int(key, default=0):
    """Get project config as int."""
    val = get_project_config(key)
    if val is None:
        return default
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


# ── Sync tracking ──

def get_unsynced_conversation_messages(conv_id):
    """Return conversation messages that haven't been synced to knowledge base.
    Excludes [SYS] system messages.
    """
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """SELECT cm.id, cm.content, cm.sender_id,
                  (SELECT name FROM users WHERE id = cm.sender_id) as sender_name
           FROM conversation_messages cm
           WHERE cm.conversation_id = ? AND cm.synced = 0
           AND cm.content NOT LIKE '[SYS]%'
           ORDER BY cm.id ASC""",
        (conv_id,),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def mark_conversation_message_synced(msg_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE conversation_messages SET synced = 1 WHERE id = ?", (msg_id,))
    conn.commit()
    conn.close()
