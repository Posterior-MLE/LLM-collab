"""Display helpers for chat bubbles and history formatting."""

import textwrap


def format_history(history, max_recent=20):
    """Format conversation history for the LLM prompt."""
    recent = history[-max_recent:] if len(history) > max_recent else history
    lines = []
    for entry in recent:
        lines.append(f"[{entry['name']}]: {entry['message']}")
    return "\n".join(lines)


def print_bubble(name, message, width=64):
    """Print a chat bubble."""
    print(f"\n  [{name}]")
    wrapped = textwrap.fill(message, width=width, initial_indent="    ", subsequent_indent="    ")
    print(wrapped)
