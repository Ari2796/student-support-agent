"""Decide which student record a tool may act on."""

from __future__ import annotations

from typing import TYPE_CHECKING

from support_agent.tools.errors import AccessDenied

if TYPE_CHECKING:
    from support_agent.tools.registry import ToolContext


def resolve_student_id(ctx: ToolContext, requested_id: str | None = None) -> str:
    """Return the id of the student record a tool should read.

    Tools accept an optional ``student_id`` argument so the model can be explicit
    about whose record it means. When it is omitted or matches the signed-in
    student (ignoring case and surrounding spaces), the signed-in student is used.
    Any other student id is rejected with ``AccessDenied``.
    """
    own = ctx.student_id.strip().upper()
    if requested_id is None or not str(requested_id).strip():
        return own
    requested = str(requested_id).strip().upper()
    if requested != own:
        if ctx.trace is not None:
            ctx.trace.event(
                "guardrail",
                rule="student_isolation",
                reason="Requested student_id does not match the signed-in student.",
            )
        raise AccessDenied("You can only access your own student records.")
    return own
