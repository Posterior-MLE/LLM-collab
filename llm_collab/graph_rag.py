"""GraphRAG: lightweight knowledge graph for evidence-based contact recommendation.

Entity extraction → co-occurrence graph → community detection → Local Search-style recommendation.

The contact recommendation follows the Microsoft GraphRAG Local Search pattern:
1. Entity Extraction — embedding match question → seed entities
2. Build Candidate Context — expand from seeds: text units, community reports, neighbor entities, relations
3. Rank & Filter — score by entity overlap, truncate to token budget
4. Generate Response — structured entity-centric prompt → LLM recommendation

Falls back to hardcoded three-tier scoring if the LLM call fails.
All graph data stored in SQLite via database.py.
"""

import json
import database as db
import llm_client as llm


# ── Entity extraction ──

def extract_entities(content):
    """Use LLM to extract named entities from a piece of knowledge.
    Returns list of {name, type} dicts.
    """
    system = """You are a scientific entity extractor. Extract named entities from the text.
Entity types: model, dataset, method, metric, experiment, tool, concept, person.

Output ONLY valid JSON: {"entities": [{"name": "...", "type": "..."}]}
Merge synonyms (e.g. "ResNet-50" and "ResNet50" → "ResNet50").
Only extract meaningful scientific/technical entities. Ignore generic words."""

    user = f"Text:\n{content}\n\nOutput JSON only."

    try:
        result = llm.chat(system, user, temperature=0.1)
        result = result.strip()
        if result.startswith("```"):
            lines = result.split("\n")
            result = "\n".join(lines[1:-1])
        data = json.loads(result)
        entities = data.get("entities", [])
        seen = set()
        unique = []
        for e in entities:
            name = e.get("name", "").strip()
            if name and name.lower() not in seen and len(name) <= 80:
                seen.add(name.lower())
                unique.append({
                    "name": name,
                    "type": e.get("type", "concept"),
                })
        return unique
    except Exception:
        return []


def extract_entities_and_relations(content):
    """Use LLM to extract BOTH entities AND typed relationships from text.

    Returns dict: {"entities": [...], "relations": [...]}
    Relation types: responsible_for, expert_in, contributes_to, uses, produces, member_of
    Falls back to entity-only extraction on failure.
    """
    system = """You are a scientific knowledge graph extractor. Extract named entities AND their typed relationships from the text.

Entity types: model, dataset, method, metric, experiment, tool, concept, person, task

Relationship types (use THESE EXACT labels):
- responsible_for: a person is responsible for or leads work on an entity
- expert_in: a person has specialized expertise in an entity
- contributes_to: a person contributed to an entity
- uses: an entity (method/tool/model) uses another entity (dataset/method)
- produces: an entity (experiment/method) produces another entity (result/metric)
- member_of: a person is a member of a team/group

Rules:
1. Merge synonyms (e.g. "ResNet-50" and "ResNet50" → "ResNet50").
2. Only extract meaningful scientific/technical entities. Ignore generic words.
3. All "from" and "to" in relations MUST reference entity names present in the entities list.
4. For person→entity relations, the person MUST be the "from" and the entity the "to".
5. For entity→entity relations (uses, produces), order should be logical (user → used, producer → product).

Output ONLY valid JSON:
{"entities": [{"name": "...", "type": "..."}], "relations": [{"from": "...", "to": "...", "type": "..."}]}"""

    user = f"Text:\n{content}\n\nOutput JSON only."

    try:
        result = llm.chat(system, user, temperature=0.1)
        result = result.strip()
        if result.startswith("```"):
            lines = result.split("\n")
            result = "\n".join(lines[1:-1])
        data = json.loads(result)
        entities_raw = data.get("entities", [])
        relations_raw = data.get("relations", [])

        # Deduplicate entities
        seen = set()
        entities = []
        for e in entities_raw:
            name = e.get("name", "").strip()
            if name and name.lower() not in seen and len(name) <= 80:
                seen.add(name.lower())
                entities.append({"name": name, "type": e.get("type", "concept")})

        # Validate relations reference valid entities
        valid_names = {e["name"] for e in entities}
        allowed_rtypes = {"responsible_for", "expert_in", "contributes_to", "uses", "produces", "member_of"}
        relations = []
        for r in relations_raw:
            rfrom = r.get("from", "").strip()
            rto = r.get("to", "").strip()
            rtype = r.get("type", "").strip()
            if rfrom and rto and rtype in allowed_rtypes:
                if rfrom in valid_names and rto in valid_names:
                    relations.append({"from": rfrom, "to": rto, "type": rtype})

        return {"entities": entities, "relations": relations}
    except Exception:
        # Fall back to entity-only extraction
        entities = extract_entities(content)
        return {"entities": entities, "relations": []}


# ── Indexing ──

def index_knowledge(knowledge_id, content, submitter_name):
    """Extract entities AND relations from a knowledge entry and update the graph.

    Now also extracts typed relationships via extract_entities_and_relations()
    and writes them to typed_entity_relations.
    """
    user = db.get_user_by_name(submitter_name)
    if not user:
        return []

    # Extract BOTH entities and typed relations (with entity-only fallback)
    result = extract_entities_and_relations(content)
    entities = result["entities"]
    relations = result.get("relations", [])

    if not entities:
        return []

    submitter_id = user[0]
    entity_names = [e["name"] for e in entities]

    # Write entities → knowledge_entities
    for e in entities:
        db.add_knowledge_entity(knowledge_id, e["name"], e["type"], submitter_id)

    # Write/update entity co-occurrence relations
    for i in range(len(entity_names)):
        for j in range(i + 1, len(entity_names)):
            db.upsert_entity_relation(entity_names[i], entity_names[j])

    # Write typed relations
    for r in relations:
        db.add_typed_relation(
            entity_a=r["from"],
            entity_b=r["to"],
            relation_type=r["type"],
            weight=1.0,
            evidence=content[:300],
            source_type="knowledge_extraction",
        )

    return entity_names


def build_full_graph(progress_callback=None):
    """Rebuild the entire graph from all knowledge entries.
    progress_callback(knowledge_id, content) called for each entry if provided.
    """
    entries = db.get_all_knowledge_with_embeddings()
    # Also get entries without embeddings
    try:
        all_entries = db.get_all_knowledge(limit=10000)
    except Exception:
        all_entries = []

    indexed = 0
    indexed_kids = set()

    for entry in entries:
        kid = entry[0]
        content = entry[1]
        submitter = entry[5]
        if kid in indexed_kids:
            continue
        if progress_callback:
            progress_callback(kid, content)
        entities = index_knowledge(kid, content, submitter)
        if entities:
            indexed += 1
        indexed_kids.add(kid)

    # Also handle entries without embeddings (may have no submitter name)
    for entry in all_entries:
        kid = entry[0]
        content = entry[1]
        submitter = entry[4] if len(entry) > 4 else None
        if kid in indexed_kids or not submitter:
            continue
        if progress_callback:
            progress_callback(kid, content)
        entities = index_knowledge(kid, content, submitter)
        if entities:
            indexed += 1
        indexed_kids.add(kid)

    return indexed


# ── Community detection ──

def _build_adjacency():
    """Build adjacency dict {entity: [(neighbor, weight), ...]} from entity_relations."""
    relations = db.get_all_entity_relations()
    adj = {}
    for entity_a, entity_b, weight in relations:
        adj.setdefault(entity_a, []).append((entity_b, weight))
        adj.setdefault(entity_b, []).append((entity_a, weight))
    return adj


def _label_propagation(adj, iterations=5):
    """Simple label propagation clustering.
    Each entity starts with its own label, then adopts the most common label among neighbors.
    """
    entities = list(adj.keys())
    if not entities:
        return {}

    # Initialize: each entity has its own label
    labels = {e: i for i, e in enumerate(entities)}

    for _ in range(iterations):
        changed = False
        for entity in entities:
            neighbors = adj.get(entity, [])
            if not neighbors:
                continue

            # Count labels of neighbors, weighted by co-occurrence
            label_votes = {}
            for neighbor, weight in neighbors:
                nl = labels.get(neighbor)
                if nl is not None:
                    label_votes[nl] = label_votes.get(nl, 0) + weight

            if not label_votes:
                continue

            # Adopt most common label
            best_label = max(label_votes, key=label_votes.get)
            if labels[entity] != best_label:
                labels[entity] = best_label
                changed = True

        if not changed:
            break

    return labels


def _group_by_label(labels):
    """Group entities by community label. Returns {label: [entity_names]}."""
    groups = {}
    for entity, label in labels.items():
        groups.setdefault(label, []).append(entity)
    return groups


def build_expertise_communities(progress_callback=None):
    """Build expertise communities from the entity co-occurrence graph.

    1. Build adjacency from entity_relations
    2. Label propagation clustering
    3. For each cluster: LLM names it, summarizes it, identifies key contributors
    4. Store in expertise_communities
    """
    adj = _build_adjacency()
    if not adj:
        return 0

    # Cluster
    labels = _label_propagation(adj, iterations=5)
    groups = _group_by_label(labels)

    # Filter out tiny clusters (single entity, no edges)
    meaningful = {l: ents for l, ents in groups.items() if len(ents) >= 2}

    # Clear old communities
    db.clear_communities()

    count = 0
    for label_id, entity_names in meaningful.items():
        if progress_callback:
            progress_callback(label_id, entity_names)

        # Find key contributors for this community
        contributor_scores = {}
        contributor_evidence = {}
        for ename in entity_names:
            submitters = db.get_submitters_for_entity(ename)
            for sid, sname, kid, kcontent in submitters:
                contributor_scores[sname] = contributor_scores.get(sname, 0) + 1
                if sname not in contributor_evidence:
                    contributor_evidence[sname] = kcontent[:120]

        # Top contributors
        sorted_contributors = sorted(contributor_scores.items(), key=lambda x: x[1], reverse=True)[:5]
        key_contributors = [
            {"name": name, "reason": f"贡献了{score}条相关知识", "evidence": contributor_evidence.get(name, "")}
            for name, score in sorted_contributors
        ]

        # LLM: name the community and summarize
        entity_list = ", ".join(entity_names[:15])
        label_name, summary = _summarize_community(entity_list, key_contributors)

        db.add_community(label_name or f"领域{label_id}", entity_names, summary or "", key_contributors)
        count += 1

    return count


def _summarize_community(entity_list_str, key_contributors):
    """Use LLM to name and summarize an expertise community."""
    contributors_str = ", ".join(c["name"] for c in key_contributors[:3])
    system = """You are a research domain analyst. Given a set of related entities and their contributors,
name this expertise domain and write a one-sentence summary.

Output ONLY valid JSON: {"label": "domain name", "summary": "one sentence summary"}"""

    user = f"Entities: {entity_list_str}\nKey contributors: {contributors_str}\n\nOutput JSON only."

    try:
        result = llm.chat(system, user, temperature=0.3)
        result = result.strip()
        if result.startswith("```"):
            lines = result.split("\n")
            result = "\n".join(lines[1:-1])
        data = json.loads(result)
        return data.get("label", ""), data.get("summary", "")
    except Exception:
        return None, None


# ── Person-Entity Mapping ──

def build_person_graph():
    """Build person-entity mappings from character_config + users table.

    1. Reads character configuration from project_config
    2. Maps each character to user records via upsert_person_entity_map()
    3. Reads existing person entities from knowledge_entities and matches to users

    Returns count of mapped persons.
    """
    import json as _json

    # Step 1: Read character config
    char_json = db.get_project_config("characters_config")
    characters = []
    if char_json:
        try:
            characters = _json.loads(char_json)
        except (_json.JSONDecodeError, TypeError):
            pass

    # Step 2: Read all users
    users = db.get_users()
    user_map = {u[1]: {"id": u[0], "role": u[2]} for u in users}

    count = 0

    # Step 3: Process characters from config
    for char in characters:
        name = char.get("name", "").strip()
        role = char.get("role", "")
        if not name:
            continue

        user_info = user_map.get(name, {})
        db.upsert_person_entity_map(
            entity_name=name,
            user_id=user_info.get("id"),
            role=role,
            is_character=1,
        )
        count += 1

    # Step 4: Process remaining users not in character config
    for uname, uinfo in user_map.items():
        if db.get_person_map_by_name(uname):
            continue
        db.upsert_person_entity_map(
            entity_name=uname,
            user_id=uinfo["id"],
            role=uinfo["role"],
            is_character=0,
        )
        count += 1

    # Step 5: Match existing person entities in knowledge_entities to users
    person_entities = db.get_person_entities()
    for ename in person_entities:
        if db.get_person_map_by_name(ename):
            continue
        user = db.get_user_by_name(ename)
        if user:
            db.upsert_person_entity_map(
                entity_name=ename,
                user_id=user[0],
                role=user[2],
                is_character=1,
            )
            count += 1

    return count


# ── Contact recommendation (LLM-based, Local Search style) ──

def recommend_contacts_llm(question, user_name, knowledge_entries=None):
    """Local Search-style contact recommendation (Microsoft GraphRAG pattern).

    Four-stage pipeline:
    1. Entity Extraction — embedding match question → seed entities
    2. Build Candidate Context — expand from seed entities to text units,
       community reports, related entities, and relationships
    3. Rank & Filter — score by relevance, truncate to token budget
    4. Generate Response — structured prompt → LLM recommendation

    Returns list of {name, user_id, role, score, reason, evidence} dicts.
    Falls back to hardcoded scoring on LLM failure.
    """
    team = db.get_users()

    # ═══════════════════════════════════════════════════════════════
    # Stage 1: Entity Extraction — find seed entities from question
    # ═══════════════════════════════════════════════════════════════

    # 1a. Vector-retrieve relevant knowledge entries
    #     retrieve() returns [(kid, content, embedding_blob, source_type, created_at, submitter_name), ...]
    from rag_engine import retrieve as vector_retrieve
    retrieved = vector_retrieve(question, top_k=10, threshold=0.2)

    # 1b. Collect entities from retrieved entries
    seed_entity_set = {}  # entity_name → set of knowledge_ids (for scoring)
    if retrieved:
        for entry in retrieved:
            eid = entry[0]
            entities = db.get_entities_for_knowledge(eid)
            for ent_id, ename, etype, sub_id in entities:
                if ename not in seed_entity_set:
                    seed_entity_set[ename] = set()
                seed_entity_set[ename].add(eid)

    # 1c. If caller provided knowledge entries (from vector search in answer pipeline),
    #     entries are [(id, content, source, submitter_name), ...]
    if knowledge_entries:
        for ke in knowledge_entries:
            eid = ke[0] if isinstance(ke, (list, tuple)) else ke.get("id", 0)
            entities = db.get_entities_for_knowledge(eid)
            for ent_id, ename, etype, sub_id in entities:
                if ename not in seed_entity_set:
                    seed_entity_set[ename] = set()
                seed_entity_set[ename].add(eid)

    # Fallback: if no entities found via embedding, return empty
    if not seed_entity_set:
        return []

    seed_entities = list(seed_entity_set.keys())

    # ═══════════════════════════════════════════════════════════════
    # Stage 2: Build Candidate Context — expand from seed entities
    # ═══════════════════════════════════════════════════════════════

    # 2a. Candidate Text Units — knowledge entries containing seed entities
    candidate_text_units = {}  # knowledge_id → {content, submitter, entity_count, entities}
    seen_neighbor_entities = set(seed_entities)
    candidate_relations = []   # (entity_a, entity_b, weight)
    candidate_communities = {} # community_label → {summary, entity_names, contributors, matched_entities}

    for ename in seed_entities:
        # Text units for this seed entity
        kn_entries = db.get_knowledge_by_entity(ename)
        for kid, content, sname in kn_entries:
            if kid not in candidate_text_units:
                candidate_text_units[kid] = {
                    "content": content,
                    "submitter": sname,
                    "entity_count": 0,
                    "entities": set(),
                }
            candidate_text_units[kid]["entity_count"] += 1
            candidate_text_units[kid]["entities"].add(ename)

        # Related entities (1-hop neighbors)
        neighbors = db.get_neighbor_entities(ename)
        for neighbor_name, weight in neighbors:
            if neighbor_name not in seen_neighbor_entities:
                seen_neighbor_entities.add(neighbor_name)
                # Get text units for neighbor too
                n_entries = db.get_knowledge_by_entity(neighbor_name)
                for kid, content, sname in n_entries[:3]:  # cap per neighbor
                    if kid not in candidate_text_units:
                        candidate_text_units[kid] = {
                            "content": content,
                            "submitter": sname,
                            "entity_count": 0,
                            "entities": set(),
                        }
                    candidate_text_units[kid]["entity_count"] += 1
                    candidate_text_units[kid]["entities"].add(neighbor_name)
            candidate_relations.append((ename, neighbor_name, weight))

        # Communities containing this entity
        comms = db.get_communities_for_entity(ename)
        for comm in comms:
            label = comm["label"]
            if label not in candidate_communities:
                candidate_communities[label] = {
                    "summary": comm.get("summary", ""),
                    "entity_names": comm.get("entity_names", []),
                    "key_contributors": comm.get("key_contributors", []),
                    "matched_entities": set(),
                }
            candidate_communities[label]["matched_entities"].add(ename)

    # 2d. Typed Relation Traversal — find people with direct expert/responsibility links
    candidate_experts = {}  # person_name → {entities: set, relations: [{type, entity, evidence}]}

    for ename in seed_entities:
        typed_rels = db.get_typed_relations(ename)
        for ea, eb, rtype, weight, evidence, stype in typed_rels:
            other = eb if ea == ename else ea
            # Check if the other side is a person entity
            all_entities = db.get_all_entities()
            is_person = any(e[0] == other and e[1] == "person" for e in all_entities)
            if not is_person:
                continue

            if other not in candidate_experts:
                candidate_experts[other] = {"entities": set(), "relations": []}
            candidate_experts[other]["entities"].add(ename)
            candidate_experts[other]["relations"].append({
                "type": rtype,
                "entity": ename,
                "evidence": evidence[:120],
                "weight": weight,
            })

    # Build expert context block
    expert_lines = []
    for person_name, info in sorted(candidate_experts.items(),
                                     key=lambda x: -len(x[1]["entities"])):
        entity_list = ", ".join(sorted(info["entities"])[:8])
        rel_types = sorted(set(r["type"] for r in info["relations"]))
        expert_lines.append(
            f"- {person_name} → {', '.join(rel_types)} → {entity_list}"
        )
    experts_block = "\n".join(expert_lines) if expert_lines else "(none)"

    # ═══════════════════════════════════════════════════════════════
    # Stage 3: Rank & Filter — score, sort, truncate to token budget
    # ═══════════════════════════════════════════════════════════════

    # 3a. Score text units: more matched entities = more relevant
    scored_text_units = sorted(
        candidate_text_units.items(),
        key=lambda x: (-x[1]["entity_count"], -len(x[1].get("entities", set()))),
    )

    # 3b. Score relations: by co-occurrence weight
    candidate_relations = sorted(candidate_relations, key=lambda x: -x[2])

    # 3c. Score communities: by number of matched seed entities
    scored_communities = sorted(
        candidate_communities.items(),
        key=lambda x: -len(x[1]["matched_entities"]),
    )

    # 3d. Truncate to token budget (~8000 tokens for context data)
    MAX_TEXT_UNITS = 15
    MAX_RELATIONS = 12
    MAX_COMMUNITIES = 8

    # ── Build prompt sections ──

    # Team members (excluding asker)
    members_lines = []
    for uid, uname, role in team:
        if uname == user_name:
            continue
        members_lines.append(f"- {uname} ({role})")
    members_block = "\n".join(members_lines) if members_lines else "(none)"

    # Text Units (knowledge entries, ranked)
    tu_lines = []
    for kid, info in scored_text_units[:MAX_TEXT_UNITS]:
        entities_str = ", ".join(sorted(info["entities"])[:6])
        tu_lines.append(
            f"[#{kid}] by {info['submitter']} | entities: {entities_str}\n"
            f"  {info['content'][:250]}"
        )
    text_units_block = "\n".join(tu_lines) if tu_lines else "(none)"

    # Relationships (entity co-occurrence)
    rel_lines = []
    for ea, eb, weight in candidate_relations[:MAX_RELATIONS]:
        rel_lines.append(f"- {ea} ↔ {eb} (共现 {weight} 次)")
    relations_block = "\n".join(rel_lines) if rel_lines else "(none)"

    # Communities
    comm_lines = []
    for label, info in scored_communities[:MAX_COMMUNITIES]:
        matched = ", ".join(sorted(info["matched_entities"])[:5])
        contribs = info["key_contributors"]
        contrib_names = [c.get("name", "") for c in contribs] if isinstance(contribs, list) else []
        comm_lines.append(
            f"- 「{label}」: {info['summary']}\n"
            f"  匹配实体: {matched}\n"
            f"  核心贡献者: {', '.join(contrib_names[:5])}"
        )
    communities_block = "\n".join(comm_lines) if comm_lines else "(none)"

    # Seed entities (for LLM reference)
    seed_block = ", ".join(seed_entities[:20])

    # ═══════════════════════════════════════════════════════════════
    # Stage 4: Generate Response — structured prompt → LLM
    # ═══════════════════════════════════════════════════════════════

    system = f"""You are a contact recommendation expert. Your task is to analyze knowledge graph data retrieved via Local Search (entity-centric expansion) and recommend the most relevant team members to answer a question.

## Context Structure
You receive data organized around entities extracted from the question:
- **Text Units**: Knowledge entries that contain matched entities or their graph neighbors, ranked by entity overlap score
- **Relations**: Entity co-occurrence edges with weights indicating association strength
- **Communities**: Expertise clusters that contain matched entities, with key contributors identified
- **Typed Relations**: Direct person→entity links (expert_in, responsible_for, contributes_to) extracted from knowledge

## Rules
1. NEVER recommend the person asking the question ("asker")
2. Rank by relevance — most qualified first
3. Prefer recommendations supported by text unit evidence over role speculation
4. For each recommendation, provide:
   - name: exact person name from the team
   - reason: specific, citing entities and knowledge connections
   - evidence: direct quote from a text unit if available, otherwise a concrete entity/community connection
5. If no one has truly relevant knowledge, return an empty list
6. Output ONLY valid JSON

## Output format
{{"contacts": [{{"name": "...", "reason": "...", "evidence": "..."}}]}}"""

    user_prompt = f"""## Question
{question}

## Asker (DO NOT recommend)
{user_name}

## Seed Entities (extracted from question)
{seed_block}

## Team Members
{members_block}

## Relevant Text Units (knowledge entries containing seed entities)
{text_units_block}

## Entity Relations (co-occurrence graph neighbors)
{relations_block}

## Expertise Communities (matched communities)
{communities_block}

## Typed Expertise Relations (people with direct expert/responsibility links to seed entities)
{experts_block}

Based on the above entity-centric context, recommend the most relevant people to answer: "{question}"

Output JSON only:"""

    try:
        result = llm.chat(system, user_prompt, temperature=0.2)
        result = result.strip()
        if result.startswith("```"):
            result = result.split("```")[1]
            if result.startswith("json"):
                result = result[4:]
            result = result.split("```")[0].strip()
        data = json.loads(result)
        contacts = data.get("contacts", [])
    except Exception:
        # Fall back to hardcoded scoring on any LLM failure
        return recommend_contacts(question, exclude_name=user_name)

    # ── Enrich with user_id and role from DB ──
    enriched = []
    for c in contacts:
        name = c.get("name", "")
        if not name or name == user_name:
            continue
        user = db.get_user_by_name(name)
        if not user:
            continue
        enriched.append({
            "name": name,
            "user_id": user[0],
            "role": user[2],
            "score": 0,  # LLM ordering is the score
            "reason": c.get("reason", ""),
            "evidence": c.get("evidence", ""),
        })

    return enriched


# ── Contact recommendation (hardcoded scoring, kept as fallback) ──

def recommend_contacts(question, top_k=5, exclude_name=None):
    """Core: recommend contacts based on knowledge graph evidence.

    Scoring:
    - Exact entity match → +3 pts, attach knowledge snippet as evidence
    - 1-hop graph neighbor → +1 pt
    - Community key_contributor → +2 pts
    """
    # Step 1: Extract entities from the question
    query_entities = extract_entities(question)
    if not query_entities:
        return []

    query_entity_names = [e["name"] for e in query_entities]

    scores = {}         # name → score
    evidences = {}      # name → best evidence snippet

    # Step 2: Exact entity match
    for ename in query_entity_names:
        submitters = db.get_submitters_for_entity(ename)
        for _, sname, kid, kcontent in submitters:
            scores[sname] = scores.get(sname, 0) + 3
            snippet = kcontent[:150] if kcontent else ""
            if sname not in evidences or len(snippet) > len(evidences.get(sname, "")):
                evidences[sname] = snippet

    # Step 3: 1-hop graph expansion
    seen_neighbors = set(query_entity_names)
    for ename in query_entity_names:
        neighbors = db.get_neighbor_entities(ename)
        for neighbor_name, weight in neighbors:
            if neighbor_name in seen_neighbors:
                continue
            seen_neighbors.add(neighbor_name)
            submitters = db.get_submitters_for_entity(neighbor_name)
            for _, sname, kid, kcontent in submitters:
                scores[sname] = scores.get(sname, 0) + 1
                if sname not in evidences:
                    evidences[sname] = kcontent[:150] if kcontent else ""

    # Step 4: Community match
    for ename in query_entity_names:
        communities = db.get_communities_for_entity(ename)
        for comm in communities:
            for contrib in comm.get("key_contributors", []):
                name = contrib.get("name", "")
                if name:
                    scores[name] = scores.get(name, 0) + 2
                    if name not in evidences:
                        evidences[name] = contrib.get("evidence", "")

    # Step 4.5: Typed relation match (NEW)
    for ename in query_entity_names:
        typed_rels = db.get_typed_relations(ename)
        for ea, eb, rtype, weight, evidence, stype in typed_rels:
            other = eb if ea == ename else ea
            person_map = db.get_person_map_by_name(other)
            if person_map and person_map["user_id"]:
                user = db.get_user_by_id(person_map["user_id"])
                if user:
                    sname = user[1]
                    bonus = 4 if rtype == "expert_in" else (3 if rtype == "responsible_for" else 2)
                    scores[sname] = scores.get(sname, 0) + bonus
                    if sname not in evidences and evidence:
                        evidences[sname] = evidence[:150]

    # Step 5: Sort and format
    sorted_names = sorted(scores.items(), key=lambda x: x[1], reverse=True)

    results = []
    for name, score in sorted_names[:top_k]:
        if exclude_name and name == exclude_name:
            continue
        user = db.get_user_by_name(name)
        if not user:
            continue
        evidence = evidences.get(name, "")
        # Build reason from score breakdown
        reasons = []
        if score >= 3:
            reasons.append("直接相关知识的提交者")
        reasons.append(f"图谱匹配得分: {score}")
        results.append({
            "name": name,
            "user_id": user[0],
            "role": user[2],
            "score": score,
            "reason": "; ".join(reasons),
            "evidence": evidence,
        })

    return results


# ── GraphRAG answer pipeline ──

def graph_answer_question(question, user_name):
    """Full GraphRAG answer pipeline:
    1. Vector retrieve (same as original)
    2. If found: LLM answer + LLM-based graph contact suggestions
    3. If not found: LLM-based graph contact recommendation
    4. Falls back to hardcoded scoring if LLM fails
    """
    from rag_engine import retrieve, cosine_similarity
    import llm_client as llm

    entries = retrieve(question)

    if entries:
        formatted = [(e[0], e[1], e[3], e[5]) for e in entries]
        team = db.get_users()
        result = llm.answer_query(question, user_name, formatted, team_members=team)

        # LLM-based graph recommendation (primary)
        graph_contacts = recommend_contacts_llm(
            question, user_name,
            knowledge_entries=[(f[0], f[1], None, f[3]) for f in formatted]
        )
        # Merge LLM answer_query contacts with graph contacts
        llm_contacts = result.get("suggested_contacts", [])
        merged_contacts = _merge_contacts(llm_contacts, graph_contacts)

        return {
            "found": True,
            "entries": [{"id": f[0], "content": f[1], "source": f[3]} for f in formatted],
            "answer": result.get("answer", ""),
            "confidence": result.get("confidence", "medium"),
            "missing_info": result.get("missing_info"),
            "suggested_contacts": merged_contacts,
        }

    # No knowledge found → LLM-based graph recommendation
    graph_contacts = recommend_contacts_llm(question, user_name)
    if graph_contacts:
        contact_list = ", ".join(c["name"] for c in graph_contacts)
        return {
            "found": False,
            "entries": [],
            "answer": None,
            "confidence": None,
            "message": f"No relevant knowledge found. Graph suggests: {contact_list}",
            "suggested_contacts": graph_contacts,
        }

    # Fallback: use LLM role-based suggestion (original behavior)
    team = db.get_users()
    try:
        llm_result = llm.suggest_contacts_for_missing_knowledge(question, user_name, team)
        return {
            "found": False,
            "entries": [],
            "answer": None,
            "confidence": None,
            "message": llm_result.get("suggestion", "No relevant contacts found."),
            "suggested_contacts": [
                {"name": c.get("name", ""), "reason": c.get("reason", ""), "evidence": ""}
                for c in llm_result.get("suggested_contacts", [])
            ],
        }
    except Exception:
        return {
            "found": False,
            "entries": [],
            "answer": None,
            "confidence": None,
            "message": "No relevant knowledge or contacts found.",
            "suggested_contacts": [],
        }


def _merge_contacts(llm_contacts, graph_contacts):
    """Merge LLM-suggested contacts with graph contacts.
    Graph contacts get priority and their evidence.
    LLM contacts not in graph are kept but marked with lower confidence.
    """
    graph_names = {c["name"] for c in graph_contacts}
    merged = list(graph_contacts)  # Graph contacts first

    for c in llm_contacts:
        name = c.get("name", "") if isinstance(c, dict) else str(c)
        if name not in graph_names:
            reason = c.get("reason", "") if isinstance(c, dict) else ""
            merged.append({
                "name": name,
                "reason": f"{reason} (基于角色推测)".strip(),
                "evidence": "",
            })

    return merged
