"""LLM simulation logic — group chat and private chat response generation."""

import json
import llm_client as llm

from .characters import build_personas_block, get_characters_from_config


def _format_history(history, max_recent=20):
    """Format conversation history for the LLM prompt."""
    recent = history[-max_recent:] if len(history) > max_recent else history
    lines = []
    for entry in recent:
        lines.append(f"[{entry['name']}]: {entry['message']}")
    return "\n".join(lines)


def simulate_responses(history, advisor_message, characters=None, admin_name="管理员"):
    """Generate responses from team members based on conversation context.

    Args:
        history: list of {name, message} dicts
        advisor_message: the latest message from the admin
        characters: optional list of {name, role, persona} dicts.
                    If None, reads from project_config or falls back to defaults.
        admin_name: name of the project admin / team leader

    Returns list of {name, message, knowledge} dicts.
    """
    if characters is None:
        characters = get_characters_from_config()

    personas = build_personas_block(characters)
    history_text = _format_history(history)

    member_count = len(characters) if characters else 3

    system = f"""你是一个项目群组聊天模拟器。你将同时扮演以下{member_count}位成员：

{personas}

规则：
1. 根据对话历史和{admin_name}的最新发言，判断哪些成员会自然地回复
2. 不是每个人都必须回复——只有真正会接话的人才回复
3. 回复应符合各自的人设，语气自然，像真实的群聊
4. 成员之间可以互相@或回应彼此
5. 用中文回复

另外，如果某条回复中包含值得记录的事实信息（如数据、结论、进展、决策等），请在 "knowledge" 字段中提取一句简洁的知识摘要；否则设为 null。知识的提交是非常严格的，请在拥有十足的把握的情况下再进行提交。

重要：你扮演的角色具备真正的编程和任务执行能力。如果{admin_name}要求执行编程任务、数据分析、文件操作或联网搜索等，你应该设置 agent_task 字段来描述具体任务，并且你给出的agent_task必须包含能正确完成任务的所有信息。message 作为执行前的过渡语（如"我来做这个..."）。不需要执行任务时 agent_task 设为 null。

输出纯 JSON 数组：
[{{"name": "...", "message": "...", "knowledge": "事实摘要或null", "agent_task": null}}, ...]
如果收到任务，agent_task 示例：
[{{"name": "...", "message": "我来处理这个", "knowledge": null, "agent_task": {{"task": "编写Python脚本并运行"}}}}]
如果没有成员需要回复，输出空数组 []。"""

    user = f"""对话历史：
{history_text if history_text else '(这是对话的开始)'}

{admin_name}刚刚说：
[{admin_name}]: {advisor_message}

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
        raise ValueError(f"Expected JSON array, got {type(responses).__name__}")
    except json.JSONDecodeError as e:
        raise ValueError(f"LLM returned invalid JSON: {result[:200]}...") from e


def simulate_single_response(character_name, persona, history, user_message, admin_name="管理员"):
    """Generate a response from ONE character in private chat.
    Returns {name, message, knowledge} dict.
    """

    history_text = _format_history(history)

    system = f"""你是一个项目私聊模拟器。你将扮演以下成员：

### {character_name}
{persona}

规则：
1. 这是 1对1 私聊，{admin_name}的每句话都是对你说的，你必须回复
2. 回复应符合人设，语气自然，像真实的 1对1 私聊对话
3. 用中文回复

如果回复中包含值得记录的事实信息（如数据、结论、进展、决策等），请在 "knowledge" 字段中提取一句简洁的知识摘要；否则设为 null。知识的提交是非常严格的，请在拥有十足的把握的情况下再进行提交。

重要：你扮演的角色具备真正的编程和任务执行能力。如果{admin_name}要求执行编程任务、数据分析、文件操作或联网搜索等，你应该设置 agent_task 字段来描述具体任务，并且你给出的agent_task必须包含能正确完成任务的所有信息，message 作为执行前的过渡语（如"我来处理这个..."）。不需要执行任务时 agent_task 设为 null。

输出纯 JSON，不要包含其他文字：
{{"name": "{character_name}", "message": "你的回复内容", "knowledge": null, "agent_task": null}}

如果收到任务，agent_task 字段示例：
{{"name": "{character_name}", "message": "我来处理这个", "knowledge": null, "agent_task": {{"task": "具体的任务描述"}}}}"""

    user = f"""对话历史：
{history_text if history_text else '(这是对话的开始)'}

{admin_name}刚刚私聊说：
[{admin_name}]: {user_message}

请以 {character_name} 的身份回复。输出 JSON。"""

    result = llm.chat(system, user, temperature=0.8)
    result = result.strip()
    if result.startswith("```"):
        lines = result.split("\n")
        result = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
    try:
        response = json.loads(result)
        return response
    except json.JSONDecodeError as e:
        raise ValueError(f"LLM returned invalid JSON: {result[:200]}...") from e


def generate_agent_report(character_name, persona, task, result, context=None, admin_name="管理员"):
    """After an agent executes a task, generate a report in the character's voice.

    Args:
        character_name: name of the character reporting
        persona: the character's persona description
        task: the task description that was executed
        result: the task execution result from the agent
        context: optional list of {"name": ..., "message": ...} dicts from the
                 conversation, so the report can reference the ongoing discussion
        admin_name: name of the person to report to
    """
    system = f"""你是 {character_name}，刚刚完成了一项任务。请以你的身份和语气向{admin_name}汇报执行结果。

你的角色设定：
{persona}

规则：
1. 用中文，以第一人称汇报
2. 语气符合你的人设
3. 如果执行成功，提取关键结果和数据
4. 如果失败，诚实说明原因
5. 汇报应呼应对话上下文中的问题和需求，不要孤立地汇报
6. 如果有值得记录的事实信息，在 knowledge 字段提取摘要，否则设为 null。知识的提交是非常严格的，请在拥有十足的把握的情况下再进行提交。

输出纯 JSON：
{{"name": "{character_name}", "message": "汇报内容", "knowledge": null}}"""

    if context:
        ctx_lines = ["[对话上下文]"]
        for m in context[-20:]:
            ctx_lines.append(f"{m['name']}: {m['message']}")
        ctx_text = "\n".join(ctx_lines)
        user = f"{ctx_text}\n\n你执行的任务：{task}\n\n执行结果：\n{result[:3000]}"
    else:
        user = f"你执行的任务：{task}\n\n执行结果：\n{result[:3000]}"

    try:
        raw = llm.chat(system, user, temperature=0.7)
        raw = raw.strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        return json.loads(raw)
    except json.JSONDecodeError:
        return {
            "name": character_name,
            "message": f"任务执行完成。\n\n{result[:500]}",
            "knowledge": None,
        }
    except Exception:
        return {
            "name": character_name,
            "message": f"任务执行完成。\n\n{result[:500]}",
            "knowledge": None,
        }
