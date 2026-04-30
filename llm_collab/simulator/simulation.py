"""LLM simulation logic — group chat and private chat response generation."""

import json
import llm_client as llm

from .characters import build_personas_block
from .display import format_history


def simulate_responses(history, advisor_message):
    """Generate responses from team members based on conversation context.
    Returns list of {name, message, knowledge} dicts.
    """

    personas = build_personas_block()
    history_text = format_history(history)

    system = f"""你是一个科研群组聊天模拟器。你将同时扮演以下三位成员：

{personas}

规则：
1. 根据对话历史和导师的最新发言，判断哪些成员会自然地回复
2. 不是每个人都必须回复——只有真正会接话的人才回复
3. 回复应符合各自的人设，语气自然，像真实的群聊
4. 成员之间可以互相@或回应彼此
5. 用中文回复

另外，如果某条回复中包含值得记录的事实信息（如实验数据、结论、进展、决策等），请在 "knowledge" 字段中提取一句简洁的知识摘要；否则设为 null。

输出纯 JSON 数组：
[{{"name": "老组员A", "message": "...", "knowledge": "事实摘要或null"}}, ...]
如果没有成员需要回复，输出空数组 []。"""

    user = f"""对话历史：
{history_text if history_text else '(这是对话的开始)'}

导师刚刚说：
[导师]: {advisor_message}

请模拟团队成员的回复。输出 JSON 数组。"""

    result = llm.chat(system, user, temperature=0.8)
    result = result.strip()
    if result.startswith("```"):
        lines = result.split("\n")
        result = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
    try:
        responses = json.loads(result)
        if isinstance(responses, list):
            return responses
    except json.JSONDecodeError:
        print(f"\n[WARN] LLM returned invalid JSON, raw: {result[:200]}...")
    return []


def simulate_single_response(character_name, persona, history, user_message):
    """Generate a response from ONE character in private chat.
    Returns {name, message, knowledge} dict, or None if the character wouldn't reply.
    """

    history_text = format_history(history)

    system = f"""你是一个科研私聊模拟器。你将扮演以下成员：

### {character_name}
{persona}

规则：
1. 根据对话历史，以 {character_name} 的身份自然地回复导师的私聊
2. 回复应符合人设，语气自然，像真实的 1对1 私聊对话
3. 用中文回复
4. 如果当前情境下该角色不适合回复（如导师没有在对他说话），输出 {{"skip": true}}

如果回复中包含值得记录的事实信息（如实验数据、结论、进展、决策等），请在 "knowledge" 字段中提取一句简洁的知识摘要；否则设为 null。

输出纯 JSON：
{{"name": "{character_name}", "message": "...", "knowledge": "事实摘要或null"}}
如果不适合回复，输出 {{"skip": true}}。"""

    user = f"""对话历史：
{history_text if history_text else '(这是对话的开始)'}

导师刚刚私聊说：
[导师]: {user_message}

请以 {character_name} 的身份回复。输出 JSON。"""

    result = llm.chat(system, user, temperature=0.8)
    result = result.strip()
    if result.startswith("```"):
        lines = result.split("\n")
        result = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
    try:
        response = json.loads(result)
        if response.get("skip"):
            return None
        return response
    except json.JSONDecodeError:
        print(f"\n[WARN] LLM returned invalid JSON, raw: {result[:200]}...")
    return None
