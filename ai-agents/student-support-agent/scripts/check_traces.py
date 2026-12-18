"""Check that the submitted traces in logs/ are present and show their scenarios.

    python scripts/check_traces.py

For each trace it checks that the file is valid JSON, that the turn called the
model at least once, and that it shows the scenario its file name promises.
Exit code 0 means every required trace passed.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

PROJECT = Path(__file__).resolve().parents[1]
Trace = dict[str, Any]


def _events(trace: Trace, kind: str) -> list[dict[str, Any]]:
    return [e for e in trace.get("events", []) if e.get("type") == kind]


def _tools(trace: Trace) -> list[str]:
    return [e.get("tool", "") for e in _events(trace, "tool_call")]


def _policy(trace: Trace) -> str | None:
    if "search_policy" not in _tools(trace):
        return "no search_policy tool call"
    if not (trace.get("final_reply") or "").strip():
        return "empty final reply"
    return None


def _voice(trace: Trace) -> str | None:
    if not (trace.get("user_input") or "").strip():
        return "no transcribed user input"
    return None


def _multi_step(trace: Trace) -> str | None:
    if len(set(_tools(trace))) < 2:
        return "fewer than two different tools were called"
    return None


def _approval(trace: Trace) -> str | None:
    decisions = [e.get("decision") for e in _events(trace, "approval_decision")]
    if "approve" not in decisions:
        return "no approval_decision with decision 'approve' (save the turn where you said yes)"
    return None


def _failure(trace: Trace) -> str | None:
    calls = _events(trace, "tool_call")
    if not any(not c.get("ok") or (c.get("attempts") or 1) > 1 for c in calls):
        return "no failed or retried tool call (set SUPPORT_AGENT_FAULTS)"
    if trace.get("status") in (None, "error"):
        return "the turn did not finish cleanly"
    return None


SCENARIOS: dict[str, tuple[bool, Callable[[Trace], str | None]]] = {
    "01_rag_policy_query.json": (True, _policy),
    "02_voice_query.json": (False, _voice),
    "03_multi_step_tools.json": (True, _multi_step),
    "04_approval.json": (True, _approval),
    "05_simulated_failure.json": (True, _failure),
}


def check_trace(trace: Trace, scenario: Callable[[Trace], str | None]) -> list[str]:
    problems: list[str] = []
    if not _events(trace, "llm_call"):
        problems.append("no llm_call events")
    problem = scenario(trace)
    if problem:
        problems.append(problem)
    return problems


def check_logs(log_dir: Path) -> tuple[bool, dict[str, list[str]]]:
    report: dict[str, list[str]] = {}
    ok = True
    for name, (required, scenario) in SCENARIOS.items():
        path = log_dir / name
        if not path.is_file():
            if required:
                report[name] = ["missing (required)"]
                ok = False
            continue
        try:
            trace = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            report[name] = [f"not valid JSON: {exc}"]
            ok = False
            continue
        problems = check_trace(trace, scenario)
        report[name] = problems
        if problems:
            ok = False
    return ok, report


def main() -> int:
    ok, report = check_logs(PROJECT / "logs")
    for name, problems in report.items():
        status = "OK  " if not problems else "FAIL"
        print(f"{status} {name}" + ("" if not problems else ": " + "; ".join(problems)))
    print("All required traces are valid." if ok else "Some traces need fixing.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
