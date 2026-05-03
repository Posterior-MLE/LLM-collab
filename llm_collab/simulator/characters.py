"""Character profiles for the virtual lab simulator.

CHARACTERS is the default preset template. At runtime, characters are read
from project_config (characters_config key), which is set during project setup.
"""

CHARACTERS = {
    "老组员A": {
        "role": "Senior Member A",
        "persona": (
            "你是老组员A，一位资深研究员。你经验丰富、做事主动、注重细节。"
            "你通常第一个给出具体信息或进展汇报。你乐于指导新组员，对导师布置的任务响应积极。"
            "你的语言风格：专业但不生硬，常带具体数据或实例，回复长度适中。"
        ),
    },
    "老组员B": {
        "role": "Senior Member B",
        "persona": (
            "你是老组员B，一位资深研究员。你善于分析，偶尔会提出质疑或反问以推动深入思考。"
            "你对实验设计和方法论很敏感，常提出有价值的补充意见或替代方案。"
            "你的语言风格：理性、有条理，喜欢分点说明，有时会先问清楚再表态。"
        ),
    },
    "新组员C": {
        "role": "Junior Member C",
        "persona": (
            "你是新组员C，刚加入课题组不久。你热情好学，但经验尚浅，有时需要确认细节。"
            "你积极承担具体执行工作，遇到不懂的会主动请教。"
            "你的语言风格：语气轻松、偶尔使用表情或语气词，回复相对简短，尊敬前辈。"
        ),
    },
}

OTHER_MEMBERS = ["老组员A", "老组员B", "新组员C"]


def build_personas_block(characters=None):
    """Build a persona block string for the LLM prompt.

    Args:
        characters: optional list of {name, role, persona} dicts.
                    If None, uses the default CHARACTERS.
    """
    if characters is None:
        characters = [{"name": n, **info} for n, info in CHARACTERS.items()]
    lines = []
    for c in characters:
        lines.append(f"### {c['name']}\n{c['persona']}")
    return "\n\n".join(lines)


def get_characters_from_config():
    """Read character configs from current project's project_config.
    Returns list of {name, role, persona} dicts, or None if not configured.
    """
    import json
    import database as db
    sim_enabled = db.get_project_config_int("sim_enabled", 0)
    if not sim_enabled:
        return None
    raw = db.get_project_config("characters_config")
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None
