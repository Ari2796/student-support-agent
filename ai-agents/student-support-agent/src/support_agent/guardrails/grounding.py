"""Check that citations in a final answer come from this turn's retrieval. See SPEC-05."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CITATION_PATTERN = re.compile(r"\[([a-z0-9_]+#[a-z0-9-]+:\d+)\]")

NOT_FOUND_REPLY = (
    "I couldn't find this in the institute documents, so I won't guess. "
    "Please check with the Office of Student Affairs, or I can raise a support ticket for you."
)


@dataclass
class GroundingResult:
    answer: str
    valid_citations: list[str] = field(default_factory=list)
    invalid_citations: list[str] = field(default_factory=list)
    replaced: bool = False


_CITATION_WITH_SPACE = re.compile(r" ?\[([a-z0-9_]+#[a-z0-9-]+:\d+)\]")


def verify_citations(answer: str, allowed_ids: set[str]) -> GroundingResult:
    valid: list[str] = []
    invalid: list[str] = []
    for match in CITATION_PATTERN.finditer(answer):
        citation_id = match.group(1)
        if citation_id in allowed_ids:
            if citation_id not in valid:
                valid.append(citation_id)
        else:
            if citation_id not in invalid:
                invalid.append(citation_id)

    if not valid and not invalid:
        return GroundingResult(
            answer=answer, valid_citations=[], invalid_citations=[], replaced=False
        )
    if not valid:
        return GroundingResult(
            answer=NOT_FOUND_REPLY,
            valid_citations=[],
            invalid_citations=invalid,
            replaced=True,
        )

    cleaned = _CITATION_WITH_SPACE.sub(
        lambda m: m.group(0) if m.group(1) in allowed_ids else "",
        answer,
    )
    return GroundingResult(
        answer=cleaned,
        valid_citations=valid,
        invalid_citations=invalid,
        replaced=False,
    )
