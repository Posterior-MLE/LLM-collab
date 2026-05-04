"""GraphRAG: lightweight knowledge graph for evidence-based contact recommendation.

Entity extraction → co-occurrence graph → community detection → contact scoring.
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


# ── Indexing ──

def index_knowledge(knowledge_id, content, submitter_name):
    """Extract entities from a knowledge entry and update the graph.
    Called after knowledge is stored (in graph mode).
    """
    user = db.get_user_by_name(submitter_name)
    if not user:
        return []

    entities = extract_entities(content)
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


# ── Contact recommendation ──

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
    2. If found: LLM answer + graph-based contact suggestions
    3. If not found: recommend contacts from graph, no LLM guessing
    """
    # Reuse original vector retrieval
    from rag_engine import retrieve, cosine_similarity
    import llm_client as llm

    entries = retrieve(question)

    if entries:
        formatted = [(e[0], e[1], e[3], e[5]) for e in entries]
        team = db.get_users()
        result = llm.answer_query(question, user_name, formatted, team_members=team)

        # Replace contacts with graph-based recommendations (exclude asker)
        graph_contacts = recommend_contacts(question, exclude_name=user_name)
        # Merge: keep LLM contacts that overlap with graph, prefer graph evidence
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

    # No knowledge found → pure graph recommendation (exclude asker)
    graph_contacts = recommend_contacts(question, exclude_name=user_name)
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

    # Fallback: use LLM suggestion (original behavior)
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
