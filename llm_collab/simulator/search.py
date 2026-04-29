"""Web search for simulator LLM grounding — with LLM-driven search decision."""

import json
import llm_client as llm

from .display import format_history


def web_search(query, max_results=3):
    """Search the web and return formatted results for LLM context."""
    try:
        import requests
        import re

        resp = requests.get(
            "https://cn.bing.com/search",
            params={"q": query, "count": max_results},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
            timeout=10,
        )
        resp.encoding = "utf-8"
        html = resp.text

        results = []
        blocks = re.findall(r'<li class="b_algo"[^>]*>(.*?)</li>', html, re.DOTALL)
        for block in blocks[:max_results]:
            title_m = re.search(r'<h2[^>]*><a[^>]*href="([^"]*)"[^>]*>(.*?)</a></h2>', block, re.DOTALL)
            snippet_m = re.search(r'<p[^>]*>(.*?)</p>', block, re.DOTALL)
            if title_m:
                url = title_m.group(1)
                title = re.sub(r'<[^>]+>', '', title_m.group(2)).strip()
                body = re.sub(r'<[^>]+>', '', snippet_m.group(1)).strip() if snippet_m else ""
                if title:
                    results.append(f"[{title}]\n{body}\n{url}")

        return "\n\n".join(results) if results else ""
    except Exception as e:
        print(f"  [搜索失败: {e}]")
        return ""


def should_search(history, user_message):
    """Ask LLM if web search would help. Returns query string or None.
    Only triggers for factual questions, current events, or verifiable claims.
    """
    history_text = format_history(history, max_recent=5)

    system = """你是一个搜索决策助手。根据对话上下文和导师的发言，判断是否需要联网搜索来获取真实信息。
只在以下情况搜索：
- 导师询问了需要最新/真实数据的问题
- 讨论涉及需要验证的具体事实
- 话题涉及当前事件、最新进展或具体技术细节

日常闲聊、已有足够信息的讨论、纯观点交流、简单问候都不需要搜索。

输出纯 JSON：{"search_needed": true/false, "query": "中文搜索关键词"}"""

    user = f"""对话历史：
{history_text if history_text else '(对话开始)'}

导师刚刚说：
[导师]: {user_message}

需要联网搜索吗？输出 JSON。"""

    try:
        result = llm.chat(system, user, temperature=0.1)
        result = result.strip()
        if result.startswith("```"):
            lines = result.split("\n")
            result = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        decision = json.loads(result)
        if decision.get("search_needed") and decision.get("query"):
            return decision["query"]
    except (json.JSONDecodeError, Exception):
        pass
    return None
