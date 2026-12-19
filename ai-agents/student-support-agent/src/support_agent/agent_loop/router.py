"""Classify a message before the main loop runs. See SPEC-10."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Literal, cast

from support_agent.llm.base import LLMClient
from support_agent.prompts import Prompt

Route = Literal["academic", "admin", "escalate", "clarify"]
ROUTES: tuple[str, ...] = ("academic", "admin", "escalate", "clarify")
MIN_CONFIDENCE = 0.6

_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)

# The tools the main agent may use for each route.
ROUTE_TOOLS: dict[str, tuple[str, ...]] = {
    "academic": (
        "search_policy", "get_student_profile", "check_timetable", "check_lab_records",
        "check_exam_eligibility", "create_ticket",
    ),
    "admin": (
        "search_policy", "get_student_profile", "check_fee_status", "list_my_tickets",
        "create_ticket", "request_leave", "request_bonafide_certificate",
    ),
}

CLARIFY_REPLY = (
    "I can help with exams, attendance, lab records, fees, certificates, leave and "
    "support tickets. Could you tell me a little more about what you need?"
)
ESCALATION_REPLY = (
    "This needs a member of staff, so I've passed your request to a human advisor "
    "(reference {escalation_id}). They will contact you within one working day."
)


@dataclass
class RouteDecision:
    route: Route
    confidence: float
    reason: str
    attempts: int = 1


def _extract_json(text: str) -> tuple[Any | None, str | None]:
    fenced = _FENCE_RE.search(text)
    if fenced:
        try:
            return json.loads(fenced.group(1)), None
        except json.JSONDecodeError as exc:
            return None, f"invalid JSON in code fence: {exc.msg}"

    stripped = text.strip()
    try:
        return json.loads(stripped), None
    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        try:
            obj, _ = decoder.raw_decode(text, match.start())
            if isinstance(obj, dict):
                return obj, None
        except json.JSONDecodeError:
            continue
    return None, "no valid JSON object found"


def _parse_decision(text: str, attempts: int) -> tuple[RouteDecision | None, str | None]:
    data, err = _extract_json(text)
    if err is not None:
        return None, err
    if not isinstance(data, dict):
        return None, "expected a JSON object"
    route = data.get("route")
    if not isinstance(route, str) or route not in ROUTES:
        return None, f"route must be one of {ROUTES}"
    confidence = data.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        return None, "confidence must be a number between 0 and 1"
    if not (0.0 <= float(confidence) <= 1.0):
        return None, "confidence must be between 0 and 1"
    reason = data.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        return None, "reason must be a non-empty string"

    final_route: Route = cast(Route, route)
    if float(confidence) < MIN_CONFIDENCE:
        final_route = "clarify"
    return RouteDecision(
        route=final_route,
        confidence=float(confidence),
        reason=reason.strip(),
        attempts=attempts,
    ), None


class Router:
    def __init__(self, llm: LLMClient, prompt: Prompt) -> None:
        self.llm = llm
        self.prompt = prompt

    def route(self, user_text: str) -> RouteDecision:
        first_response = self.llm.complete(
            self.prompt.template,
            [{"role": "user", "content": user_text}],
            [],
        )
        first_text = first_response.text or ""
        decision, err = _parse_decision(first_text, attempts=1)
        if decision is not None:
            return decision

        repair_messages = [
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": first_text},
            {
                "role": "user",
                "content": (
                    f"Your previous reply was invalid ({err}). "
                    "Reply with only one JSON object matching: "
                    '{"route": "<academic|admin|escalate|clarify>", '
                    '"confidence": <number from 0 to 1>, "reason": "<one short sentence>"}'
                ),
            },
        ]
        second_response = self.llm.complete(self.prompt.template, repair_messages, [])
        second_text = second_response.text or ""
        decision, _ = _parse_decision(second_text, attempts=2)
        if decision is not None:
            return decision
        return RouteDecision(
            route="clarify",
            confidence=0.0,
            reason="Router output was invalid after retry.",
            attempts=2,
        )
