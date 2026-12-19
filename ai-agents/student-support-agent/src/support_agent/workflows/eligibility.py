"""Deterministic exam eligibility workflow. See SPEC-07.

This is a fixed workflow, not something the model plans: the same records must
always produce the same result.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

from support_agent.tools.errors import NotFound

if TYPE_CHECKING:
    from support_agent.tools.registry import ToolContext

MIN_ATTENDANCE = 75
CONDONATION_FLOOR = 65
LAB_RECORD_DAYS_BEFORE = 7

CITATIONS = {
    "attendance": "academic_regulations#2-attendance-requirements",
    "condonation": "academic_regulations#3-condonation-of-attendance",
    "eligibility": "academic_regulations#4-examination-eligibility",
    "fees": "fee_policy#5-hall-ticket-withholding",
    "lab_deadline": "lab_manual#2-record-submission-deadline",
    "lab_late": "lab_manual#3-late-submission",
}


def check_exam_eligibility(ctx: ToolContext, student_id: str) -> dict[str, Any]:
    student = ctx.campus.get_student(student_id)
    if student is None:
        raise NotFound(f"No student record for {student_id}")

    checks: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []

    # 1. Attendance checks (sorted by course code)
    for code in sorted(student["attendance"]):
        percent = student["attendance"][code]
        if percent >= MIN_ATTENDANCE:
            checks.append({
                "rule": "attendance",
                "course_code": code,
                "status": "pass",
                "detail": f"Attendance is {percent}% (minimum {MIN_ATTENDANCE}%).",
                "citation": CITATIONS["attendance"],
            })
        elif percent >= CONDONATION_FLOOR:
            checks.append({
                "rule": "attendance",
                "course_code": code,
                "status": "condonation_required",
                "detail": (
                    f"Attendance is {percent}%, between {CONDONATION_FLOOR}% and "
                    f"{MIN_ATTENDANCE - 1}%; condonation is required."
                ),
                "citation": CITATIONS["condonation"],
            })
            actions.append({
                "description": f"Submit condonation application (Form AC-7) for {code}.",
                "deadline": None,
                "course_code": code,
            })
        else:
            checks.append({
                "rule": "attendance",
                "course_code": code,
                "status": "fail",
                "detail": (
                    f"Attendance is {percent}%, below the condonation floor "
                    f"of {CONDONATION_FLOOR}%."
                ),
                "citation": CITATIONS["condonation"],
            })

    # 2. Fees check
    fees = student["fees"]
    outstanding = fees["outstanding"]
    currency = fees.get("currency", "INR")
    if outstanding > 0:
        checks.append({
            "rule": "fees",
            "course_code": None,
            "status": "fail",
            "detail": f"Outstanding fee dues of {currency} {outstanding}.",
            "citation": CITATIONS["fees"],
        })
    else:
        checks.append({
            "rule": "fees",
            "course_code": None,
            "status": "pass",
            "detail": "No outstanding fee dues.",
            "citation": CITATIONS["fees"],
        })

    # 3. Lab record checks (sorted by course code)
    for record in sorted(student["lab_records"], key=lambda r: r["course_code"]):
        code = record["course_code"]
        signed = record["signed_experiments"]
        total = record["total_experiments"]
        submitted = bool(record["submitted"])
        unsigned = total - signed

        if submitted and unsigned == 0:
            checks.append({
                "rule": "lab_record",
                "course_code": code,
                "status": "pass",
                "detail": f"Lab record submitted with all {total} experiment(s) signed.",
                "citation": CITATIONS["lab_deadline"],
            })
            continue

        missing_parts: list[str] = []
        if unsigned > 0:
            missing_parts.append(f"{unsigned} experiment(s) unsigned")
        if not submitted:
            missing_parts.append("record not submitted")
        missing = "; ".join(missing_parts)

        practical = ctx.campus.exam_date(code, "practical")
        if practical is None:
            checks.append({
                "rule": "lab_record",
                "course_code": code,
                "status": "action_required",
                "detail": f"Lab record incomplete ({missing}); no practical exam date scheduled.",
                "citation": CITATIONS["lab_deadline"],
            })
            actions.append({
                "description": f"Complete and submit lab record for {code} ({missing}).",
                "deadline": None,
                "course_code": code,
            })
        else:
            deadline = practical - timedelta(days=LAB_RECORD_DAYS_BEFORE)
            if ctx.today <= deadline:
                checks.append({
                    "rule": "lab_record",
                    "course_code": code,
                    "status": "action_required",
                    "detail": (
                        f"Lab record incomplete ({missing}); submit by {deadline.isoformat()}."
                    ),
                    "citation": CITATIONS["lab_deadline"],
                })
                actions.append({
                    "description": f"Complete and submit lab record for {code} ({missing}).",
                    "deadline": deadline.isoformat(),
                    "course_code": code,
                })
            else:
                checks.append({
                    "rule": "lab_record",
                    "course_code": code,
                    "status": "fail",
                    "detail": (
                        f"Lab record incomplete ({missing}) and past the "
                        f"{deadline.isoformat()} deadline."
                    ),
                    "citation": CITATIONS["lab_late"],
                })

    statuses = {c["status"] for c in checks}
    if "fail" in statuses:
        overall = "not_eligible"
    elif "condonation_required" in statuses or "action_required" in statuses:
        overall = "conditional"
    else:
        overall = "eligible"

    actions.sort(key=lambda a: (a["deadline"] is None, a["deadline"] or "", a["course_code"] or ""))

    return {
        "student_id": student["student_id"],
        "as_of": ctx.today.isoformat(),
        "overall": overall,
        "checks": checks,
        "actions": actions,
    }
