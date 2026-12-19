"""Keep the conversation sent to the model within a token budget. See SPEC-08."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from typing import Any

SUMMARY_PREFIX = "[Earlier conversation summary]"

Summarizer = Callable[[list[dict[str, Any]]], str]


def estimate_tokens(message: dict[str, Any]) -> int:
    """A rough, provider-neutral estimate: one token per four characters of JSON."""
    return math.ceil(len(json.dumps(message, ensure_ascii=False)) / 4)


def default_summarizer(messages: list[dict[str, Any]]) -> str:
    """Summarise dropped messages without calling a model."""
    lines: list[str] = []
    for message in messages:
        if message["role"] == "user":
            lines.append(f"- Student asked: {str(message['content'])[:120]}")
        elif message["role"] == "assistant" and message.get("tool_calls"):
            names = ", ".join(call["name"] for call in message["tool_calls"])
            lines.append(f"- Assistant used: {names}")
        elif message["role"] == "assistant" and message.get("content"):
            lines.append(f"- Assistant replied: {str(message['content'])[:120]}")
    return "\n".join(lines)


def _group_units(messages: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Group each assistant tool_calls message with its following tool messages."""
    units: list[list[dict[str, Any]]] = []
    i = 0
    while i < len(messages):
        msg = messages[i]
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            unit = [msg]
            i += 1
            while i < len(messages) and messages[i].get("role") == "tool":
                unit.append(messages[i])
                i += 1
            units.append(unit)
        else:
            units.append([msg])
            i += 1
    return units


def _summary_message(text: str) -> dict[str, Any]:
    return {"role": "user", "content": f"{SUMMARY_PREFIX}\n{text}"}


def fit_history(
    history: list[dict[str, Any]],
    budget_tokens: int,
    summarizer: Summarizer = default_summarizer,
) -> list[dict[str, Any]]:
    """Return the messages to send to the model, within `budget_tokens`."""
    if sum(estimate_tokens(m) for m in history) <= budget_tokens:
        return list(history)

    last_user_idx = -1
    for idx, msg in enumerate(history):
        if msg.get("role") == "user":
            last_user_idx = idx
    if last_user_idx == -1:
        return list(history)

    older = history[:last_user_idx]
    current = history[last_user_idx:]
    current_tokens = sum(estimate_tokens(m) for m in current)

    units = _group_units(older)
    if not units:
        return list(current)

    dropped: list[dict[str, Any]] = []
    for drop_count in range(1, len(units) + 1):
        dropped.extend(units[drop_count - 1])
        kept = [m for unit in units[drop_count:] for m in unit]
        kept_tokens = sum(estimate_tokens(m) for m in kept)
        summary_msg = _summary_message(summarizer(dropped))
        if estimate_tokens(summary_msg) + kept_tokens + current_tokens <= budget_tokens:
            return [summary_msg, *kept, *current]

    # All older units were dropped; trim oldest summary lines until it fits.
    lines = summarizer(dropped).splitlines()
    while lines:
        summary_msg = _summary_message("\n".join(lines))
        if estimate_tokens(summary_msg) + current_tokens <= budget_tokens:
            return [summary_msg, *current]
        lines.pop(0)
    return list(current)
