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
        # Exclude the asker from the list of suggestible contacts
        others = [m for m in team_members if m[1] != user_name]
        members_block = "\n".join(f"- {m[1]} ({m[2]})" for m in others)

    system = """You are a research knowledge assistant. Answer the user's question based on the retrieved knowledge entries.
Output ONLY valid JSON:
{
    "answer": "your answer based on the knowledge",
    "confidence": "high/medium/low",
    "missing_info": "what information is still missing, or null",
    "suggested_contacts": [{"name": "exact name from team list", "reason": "why this person might know"}]
}

CRITICAL: NEVER suggest the person who is asking the question as a contact. Only suggest OTHER people whose roles suggest they would actually know the missing information. If no one else fits, return empty array."""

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
    # Exclude the asker from the list
    others = [m for m in team_members if m[1] != user_name]
    members_desc = "\n".join(f"- {m[1]} ({m[2]})" for m in others)

    system = """You are a research team coordinator. When someone asks a question and the knowledge base has no answer,
suggest which team members might have the relevant information.

CRITICAL: NEVER suggest the person who is asking the question. Only suggest OTHER people.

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
Suggest who might be able to help. Do NOT suggest {user_name} (the asker).

Output JSON only."""

    result = chat(system, user, temperature=0.3)
    result = result.strip()
    if result.startswith("```"):
        lines = result.split("\n")
        result = "\n".join(lines[1:-1])
    return json.loads(result)


def summarize_conversation(messages):
    """Summarize a conversation for knowledge base storage.

    The summary should distill the project-relevant information from the
    conversation — facts, decisions, findings, technical details — and
    discard greetings, chit-chat, and off-topic content.
    """
    msgs_text = "\n".join(f"{m[3]}: {m[1]}" for m in messages)

    system = """你是项目的知识管理员。请从以下对话中提取**与项目相关**的有价值信息，整理成一条简洁的知识条目。

要求：
1. 只提取关于项目的事实、数据、决策、结论、技术方案、进展——跳过问候、闲聊和与项目无关的内容
2. 如果对话中没有项目相关的实质信息，直接回复"无项目相关信息"
3. 用中文撰写，简洁即可，不需要 JSON 格式

请直接输出摘要文本。"""

    return chat(system, msgs_text, temperature=0.3)


def judge_knowledge_value(sender_name, content, context=None, project_name=None):
    """Judge whether a single message contains factual knowledge worth storing.

    Args:
        sender_name: name of the message sender
        content: the message text to judge
        context: optional list of {"name": ..., "message": ...} dicts from the
                 surrounding conversation, to disambiguate the message's meaning
        project_name: optional project name for context-aware judgment

    Returns True if the message contains knowledge, False otherwise.
    """
    project_hint = f"当前项目是「{project_name}」。请判断这条消息是否包含与该项目相关的有价值信息。" if project_name else ""

    system = f"""你是项目的知识管理员。判断这条消息是否包含**与项目相关的有用信息**，值得存入知识库以便日后检索。

{project_hint}

核心原则：这条消息对项目成员以后回顾时有参考价值吗？宽松判断，宁多勿少。

值得存储（输出 YES）：
- 实验数据、指标、测试结果、性能数据
- 人员职责、分工、任务分配信息
- 技术方案、配置、操作流程、代码片段
- 对问题的分析、诊断思路、解决方案
- 项目决策、结论、发现、洞察
- 项目进展、关键节点、里程碑
- 技术讨论、建议、有见地的观点
- 对他人问题的解答或补充
- 包含具体信息的工作汇报或进度更新
- 与项目相关的任何信息性内容

不值得存储（输出 NO）：
- 纯问候、闲聊、客套话、表情
- 没有附带信息的纯提问
- 命令语法（如 /ask、/sync 等指令）
- 仅表示同意（如"好的""收到""OK"）
- 与前面消息完全重复的冗余信息

输出 ONLY 一个词：YES 或 NO。"""

    if context:
        ctx_lines = ["[对话上下文]"]
        for m in context[-20:]:  # last 20 messages for context window
            ctx_lines.append(f"{m['name']}: {m['message']}")
        ctx_text = "\n".join(ctx_lines)
        user = f"{ctx_text}\n\n[待判断]\n{sender_name}: {content}"
    else:
        user = f"Sender: {sender_name}\nMessage: {content}"

    try:
        result = chat(system, user, temperature=1)
        verdict = result.strip().upper().startswith("YES")
        label = "STORE" if verdict else "SKIP"
        preview = content[:60].replace("\n", " ") + ("…" if len(content) > 60 else "")
        print(f"[Judge] {label} | {sender_name}: {preview}")
        return verdict
    except Exception as e:
        print(f"[Judge] FAIL | {sender_name}: {e}")
        return False


def batch_judge_knowledge_value(messages, project_name=None, batch_size=15):
    """Judge multiple messages in one LLM call. Much faster than per-message judging.

    Args:
        messages: list of (sender_name, content) tuples
        project_name: optional project name
        batch_size: max messages per LLM call

    Returns list of (sender_name, content, is_knowledge) tuples.
    """
    project_hint = f"当前项目是「{project_name}」。" if project_name else ""

    system = f"""你是项目的知识管理员。对每条消息判断是否包含**与项目相关的有用信息**，值得存入知识库以便日后检索。

{project_hint}

核心原则：这条消息对项目成员以后回顾时有参考价值吗？判断标准可以宽松一点。

值得存储（输出 YES）：
- 实验数据、指标、测试结果、性能数据
- 人员职责、分工、任务分配信息
- 技术方案、配置、操作流程、代码片段
- 对问题的分析、诊断思路、解决方案
- 项目决策、结论、发现、洞察
- 项目进展、关键节点、里程碑
- 技术讨论、建议、有见地的观点
- 对他人问题的解答或补充
- 包含具体信息的工作汇报或进度更新

不值得存储（输出 NO）：
- 纯问候、闲聊、客套话、表情
- 没有附带信息的纯提问
- 命令语法（如 /ask、/sync 等指令）
- 仅表示同意（如"好的""收到""OK"）
- 与前面消息完全重复的冗余信息
- 其他你觉得与本项目根本无关的内容

输出 ONLY 一个 JSON 数组，每条消息对应一个对象：
[{{"index": 1, "verdict": "YES"}}, {{"index": 2, "verdict": "NO"}}, ...]
按输入顺序输出所有消息的判断结果。"""

    all_results = []
    for batch_start in range(0, len(messages), batch_size):
        batch = messages[batch_start:batch_start + batch_size]
        msgs_text = "\n\n".join(
            f"[{i+1}] {sender}: {content[:300]}"
            for i, (sender, content) in enumerate(batch, start=batch_start)
        )

        user = f"待判断消息：\n\n{msgs_text}\n\nOutput JSON array only."

        try:
            result = chat(system, user, temperature=0.3)
            result = result.strip()
            if result.startswith("```"):
                lines = result.split("\n")
                result = "\n".join(lines[1:-1])
            verdicts = json.loads(result)
            if not isinstance(verdicts, list):
                raise ValueError(f"Expected JSON array, got {type(verdicts).__name__}")

            for i, (sender, content) in enumerate(batch):
                idx = batch_start + i
                verdict = False
                for v in verdicts:
                    if v.get("index") == idx + 1 or v.get("index") == i + 1:
                        verdict = str(v.get("verdict", "NO")).upper().startswith("YES")
                        break
                label = "STORE" if verdict else "SKIP"
                preview = content[:60].replace("\n", " ") + ("..." if len(content) > 60 else "")
                print(f"[Judge] {label} | {sender}: {preview}")
                all_results.append((sender, content, verdict))
        except Exception as e:
            print(f"[Judge] BATCH FAIL (indices {batch_start}-{batch_start+len(batch)-1}): {e}")
            # Fall back: mark all as skip on batch failure
            for sender, content in batch:
                print(f"[Judge] SKIP (fallback) | {sender}: {content[:60]}")
                all_results.append((sender, content, False))

    return all_results
