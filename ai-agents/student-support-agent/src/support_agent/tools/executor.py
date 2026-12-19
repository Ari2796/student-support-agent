"""Run tool calls and turn the outcome into a structured result. See SPEC-06."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from support_agent.messages import ToolCall
from support_agent.tools.errors import ToolError, ToolTimeout
from support_agent.tools.registry import ToolContext, ToolRegistry

FALLBACK_UNAVAILABLE = (
    "Tell the student this campus system is temporarily unavailable right now, "
    "suggest trying again shortly, and offer to raise a support ticket."
)


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return True


def validate_arguments(schema: dict[str, Any], arguments: dict[str, Any]) -> str | None:
    """Return an error message naming the invalid field, or None if valid."""
    properties = schema.get("properties", {})
    for field_name in schema.get("required", []):
        if field_name not in arguments or arguments[field_name] is None:
            return f"Missing required field '{field_name}'"

    for field_name, value in arguments.items():
        spec = properties.get(field_name)
        if not spec:
            continue
        expected_type = spec.get("type")
        if expected_type and not _matches_type(value, expected_type):
            return f"Field '{field_name}' must be of type {expected_type}"
        if "enum" in spec and value not in spec["enum"]:
            return f"Field '{field_name}' must be one of {spec['enum']}"
        if "minimum" in spec and value < spec["minimum"]:
            return f"Field '{field_name}' must be at least {spec['minimum']}"
        if "maximum" in spec and value > spec["maximum"]:
            return f"Field '{field_name}' must be at most {spec['maximum']}"
    return None


def _run_with_timeout(fn: Callable[[], dict[str, Any]], timeout_s: float) -> dict[str, Any]:
    """Run fn in a daemon thread and raise ToolTimeout if it exceeds timeout_s."""
    done = threading.Event()
    outcome: dict[str, Any] = {}

    def target() -> None:
        try:
            outcome["value"] = fn()
        except Exception as exc:  # noqa: BLE001 - re-raised on caller thread
            outcome["error"] = exc
        finally:
            done.set()

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    if not done.wait(timeout_s):
        raise ToolTimeout(f"Tool timed out after {timeout_s}s")
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]


@dataclass
class ToolResult:
    call_id: str
    name: str
    ok: bool
    data: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    attempts: int = 1
    latency_ms: float = 0.0
    events: list[dict[str, Any]] = field(default_factory=list)

    def content(self) -> str:
        """The JSON string sent back to the model as the tool message."""
        if self.ok:
            return json.dumps({"ok": True, "data": self.data}, ensure_ascii=False)
        return json.dumps({"ok": False, "error": self.error}, ensure_ascii=False)

    def to_trace(self) -> dict[str, Any]:
        return {
            "call_id": self.call_id,
            "tool": self.name,
            "ok": self.ok,
            "attempts": self.attempts,
            "latency_ms": round(self.latency_ms, 1),
            "data": self.data,
            "error": self.error,
            "events": self.events,
        }


class ToolExecutor:
    def __init__(
        self,
        registry: ToolRegistry,
        *,
        timeout_s: float = 5.0,
        max_retries: int = 2,
        backoff_s: Sequence[float] = (0.5, 1.0),
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.registry = registry
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.backoff_s = tuple(backoff_s)
        self.sleep = sleep

    def execute(self, call: ToolCall, ctx: ToolContext) -> ToolResult:
        tool = self.registry.get(call.name)
        if tool is None:
            return ToolResult(
                call.id, call.name, ok=False, attempts=0,
                error={"code": "UNKNOWN_TOOL", "message": f"No tool named {call.name}",
                       "retryable": False},
            )

        validation_error = validate_arguments(tool.parameters, call.arguments)
        if validation_error is not None:
            return ToolResult(
                call.id, call.name, ok=False, attempts=0,
                error={
                    "code": "INVALID_ARGUMENTS",
                    "message": validation_error,
                    "retryable": False,
                },
            )

        started = time.perf_counter()
        events: list[dict[str, Any]] = []
        max_attempts = 1 + self.max_retries
        for attempt in range(1, max_attempts + 1):
            try:
                data = _run_with_timeout(
                    lambda: tool.handler(ctx, dict(call.arguments)),
                    self.timeout_s,
                )
                return ToolResult(
                    call.id, call.name, ok=True, data=data,
                    attempts=attempt,
                    latency_ms=(time.perf_counter() - started) * 1000,
                    events=events,
                )
            except ToolError as exc:
                if exc.retryable:
                    if attempt <= self.max_retries:
                        delay = (
                            self.backoff_s[min(attempt - 1, len(self.backoff_s) - 1)]
                            if self.backoff_s
                            else 0.0
                        )
                        events.append({
                            "type": "retry",
                            "attempt": attempt,
                            "error": exc.code,
                            "delay_s": delay,
                        })
                        self.sleep(delay)
                        continue
                    return ToolResult(
                        call.id, call.name, ok=False,
                        attempts=attempt,
                        latency_ms=(time.perf_counter() - started) * 1000,
                        events=events,
                        error={
                            "code": "TOOL_UNAVAILABLE",
                            "message": f"{call.name} is temporarily unavailable.",
                            "retryable": False,
                            "fallback": FALLBACK_UNAVAILABLE,
                        },
                    )
                return ToolResult(
                    call.id, call.name, ok=False,
                    attempts=attempt,
                    latency_ms=(time.perf_counter() - started) * 1000,
                    events=events,
                    error={"code": exc.code, "message": str(exc), "retryable": False},
                )
            except Exception as exc:  # noqa: BLE001 - safe failure boundary
                events.append({"type": "exception", "exception": type(exc).__name__})
                return ToolResult(
                    call.id, call.name, ok=False,
                    attempts=attempt,
                    latency_ms=(time.perf_counter() - started) * 1000,
                    events=events,
                    error={
                        "code": "INTERNAL_ERROR",
                        "message": "The tool failed due to an internal error.",
                        "retryable": False,
                    },
                )

        # Unreachable when max_retries >= 0
        return ToolResult(
            call.id, call.name, ok=False, attempts=0, events=events,
            error={
                "code": "TOOL_UNAVAILABLE",
                "message": f"{call.name} is temporarily unavailable.",
                "retryable": False,
                "fallback": FALLBACK_UNAVAILABLE,
            },
        )
