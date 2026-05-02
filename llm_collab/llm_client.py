import json
import os
import re
import numpy as np
from openai import OpenAI

_config = None
_llm_client = None
_emb_client = None


def _resolve_env(value):
    """Replace ${VAR_NAME} patterns in string values with environment variables."""
    if isinstance(value, str):
        def _replace(match):
            var_name = match.group(1)
            env_val = os.environ.get(var_name, "")
            if not env_val:
                print(f"[WARN] Environment variable '{var_name}' is not set.")
            return env_val
        return re.sub(r"\$\{(\w+)\}", _replace, value)
    if isinstance(value, dict):
        return {k: _resolve_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_env(v) for v in value]
    return value


def _load_config():
    global _config
    if _config:
        return _config
    config_path = os.path.join(os.path.dirname(__file__), "config.json")
    with open(config_path, "r") as f:
        raw = json.load(f)
    _config = _resolve_env(raw)
    return _config


def _get_llm_client():
    global _llm_client
    if _llm_client:
        return _llm_client
    cfg = _load_config()
    _llm_client = OpenAI(
        api_key=cfg["llm"]["api_key"],
        base_url=cfg["llm"]["base_url"],
    )
    return _llm_client


def _get_emb_client():
    global _emb_client
    if _emb_client:
        return _emb_client
    cfg = _load_config()
    _emb_client = OpenAI(
        api_key=cfg["embedding"]["api_key"],
        base_url=cfg["embedding"]["base_url"],
    )
    return _emb_client


def chat(system_prompt, user_message, model=None, temperature=0.3):
    """Send a chat completion request using the LLM config."""
    cfg = _load_config()
    client = _get_llm_client()
    response = client.chat.completions.create(
        model=model or cfg["llm"]["model"],
        temperature=temperature,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
    )
    return response.choices[0].message.content


def get_embedding(text):
    """Get embedding vector using the embedding config."""
    cfg = _load_config()
    client = _get_emb_client()
    response = client.embeddings.create(
        model=cfg["embedding"]["model"],
        input=text,
    )
    return np.array(response.data[0].embedding, dtype=np.float32)


def analyze_message(sender_name, content, team_members):
    """Analyze a message: determine intent, recipients, summaries, knowledge update.
    Returns a dict with intent, recipients, knowledge_update, needs_confirmation.
    """
    members_desc = "\n".join(f"- {m[1]} ({m[2]})" for m in team_members)

    system = """You are a research collaboration router. Analyze messages and output ONLY valid JSON.

For each message, determine:
1. "intent": one of [ask_question, share_knowledge, request_action, general_chat]
2. "recipients": list of {name, summary} - who needs this message, with tailored summary (empty list if no one)
3. "knowledge_update": a string summarizing key info worth storing, or null if nothing worth storing
4. "needs_confirmation": true if summaries differ from original and sender should review before sending, false otherwise

Rules:
- If the sender is asking a question to specific people, route to them
- If sharing knowledge broadly, route to all relevant members
- If the message is just a knowledge update for storage, recipients can be empty
- Summaries should be concise and actionable for each recipient
- For ask_question intent, include who might know the answer"""

    user = f"""Team members:
{members_desc}

Sender: {sender_name}
Message: {content}

Output JSON only, no other text."""

    result = chat(system, user, temperature=0.2)
    result = result.strip()
    if result.startswith("```"):
        lines = result.split("\n")
        result = "\n".join(lines[1:-1])
    return json.loads(result)


def answer_query(question, user_name, knowledge_entries, team_members=None):
    """Answer a question based on retrieved knowledge entries.
    If knowledge is incomplete, LLM analyzes team members to suggest who might fill the gaps.
    """
    if not knowledge_entries:
        return None, None

    entries_text = "\n\n---\n\n".join(
        f"[Entry {i+1}] {e[1]}" for i, e in enumerate(knowledge_entries)
    )

    members_block = ""
    if team_members:
        members_block = "\n".join(f"- {m[1]} ({m[2]})" for m in team_members)

    system = """You are a research knowledge assistant. Answer the user's question based on the retrieved knowledge entries.
Output ONLY valid JSON:
{
    "answer": "your answer based on the knowledge",
    "confidence": "high/medium/low",
    "missing_info": "what information is still missing, or null",
    "suggested_contacts": [{"name": "exact name from team list", "reason": "why this person might know"}]
}

If you suggest contacts, base it on their roles provided in the team list. Only suggest people whose roles suggest they would actually know the missing information. If no one fits, return empty array."""

    user_msg = f"""User: {user_name}
Question: {question}

Retrieved Knowledge:
{entries_text}"""

    if members_block:
        user_msg += f"""

Team members (only suggest from this list, matching names exactly):
{members_block}"""

    user_msg += "\n\nOutput JSON only."

    result = chat(system, user_msg, temperature=0.3)
    result = result.strip()
    if result.startswith("```"):
        lines = result.split("\n")
        result = "\n".join(lines[1:-1])
    return json.loads(result)


def suggest_contacts_for_missing_knowledge(question, user_name, team_members):
    """When knowledge is missing, suggest who might know."""
    members_desc = "\n".join(f"- {m[1]} ({m[2]})" for m in team_members)

    system = """You are a research team coordinator. When someone asks a question and the knowledge base has no answer,
suggest which team members might have the relevant information.

Output ONLY valid JSON:
{
    "suggestion": "your analysis of the situation",
    "suggested_contacts": [{"name": "...", "reason": "..."}],
    "recommended_action": "suggest asking X directly or suggest creating a group conversation"
}"""

    user = f"""Team members:
{members_desc}

Asker: {user_name}
Question: {question}

The knowledge base has NO relevant information on this topic.
Suggest who might be able to help.

Output JSON only."""

    result = chat(system, user, temperature=0.3)
    result = result.strip()
    if result.startswith("```"):
        lines = result.split("\n")
        result = "\n".join(lines[1:-1])
    return json.loads(result)


def summarize_conversation(messages):
    """Summarize a conversation for knowledge base storage."""
    msgs_text = "\n".join(f"{m[3]}: {m[1]}" for m in messages)

    system = """Summarize this conversation into a concise knowledge entry.
Focus on facts, decisions, and action items. Output ONLY the summary text, no JSON, no markdown."""

    return chat(system, msgs_text, temperature=0.3)


def judge_knowledge_value(sender_name, content, context=None):
    """Judge whether a single message contains factual knowledge worth storing.

    Args:
        sender_name: name of the message sender
        content: the message text to judge
        context: optional list of {"name": ..., "message": ...} dicts from the
                 surrounding conversation, to disambiguate the message's meaning

    Returns True if the message contains knowledge, False otherwise.
    """
    system = """You are a knowledge curator. Determine if this message contains factual knowledge worth storing in a knowledge base.

Worth storing (output YES):
- Experimental results, metrics, data points
- Technical methods, procedures, configurations
- Decisions, conclusions, findings
- Concrete facts about the project

NOT worth storing (output NO):
- Greetings, chit-chat, acknowledgments
- Pure questions without answers
- Vague opinions, speculation
- Command syntax (e.g. /ask, /sync)
- Content that merely agrees with or restates what someone else already said
- Redundant information already captured in earlier messages

Output ONLY a single word: YES or NO."""

    if context:
        ctx_lines = ["[对话上下文]"]
        for m in context[-20:]:  # last 20 messages for context window
            ctx_lines.append(f"{m['name']}: {m['message']}")
        ctx_text = "\n".join(ctx_lines)
        user = f"{ctx_text}\n\n[待判断]\n{sender_name}: {content}"
    else:
        user = f"Sender: {sender_name}\nMessage: {content}"

    try:
        result = chat(system, user, temperature=0.1)
        return result.strip().upper().startswith("YES")
    except Exception:
        return False
