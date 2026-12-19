"""Split markdown policy documents into chunks that can be searched and cited.

Chunk ids have the form ``<source>#<section-slug>:<n>``, for example
``fee_policy#5-hall-ticket-withholding:0``. The part before the colon is the
section id, which is what workflows and answers cite.
"""

from __future__ import annotations

from dataclasses import dataclass

from support_agent.rag.text import normalize_space, slugify, split_sentences


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    source_title: str
    section: str
    text: str

    @property
    def section_id(self) -> str:
        return self.id.rsplit(":", 1)[0]


def document_title(text: str, source: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return source.replace("_", " ").title()


def chunk_markdown(
    text: str,
    source: str,
    *,
    max_chars: int = 500,
    overlap: int = 80,
) -> list[Chunk]:
    """Return the chunks of one markdown document, in document order."""
    title = document_title(text, source)
    sections: list[tuple[str, list[str]]] = []
    heading = title
    lines: list[str] = []

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            if lines:
                sections.append((heading, lines))
                lines = []
            heading = stripped.lstrip("#").strip()
            continue
        if stripped:
            lines.append(stripped)
    if lines:
        sections.append((heading, lines))

    chunks: list[Chunk] = []
    for section_heading, section_lines in sections:
        body = normalize_space(" ".join(section_lines))
        units: list[str] = []
        for sentence in split_sentences(body):
            units.extend(_split_long_sentence(sentence, max_chars))
        if not units:
            continue

        current: list[str] = []
        for unit in units:
            candidate = " ".join([*current, unit]) if current else unit
            if current and len(candidate) > max_chars:
                chunks.append(
                    _make_chunk(source, title, section_heading, " ".join(current), chunks)
                )
                overlap_sentences = _take_overlap(current, overlap)
                while overlap_sentences and len(" ".join([*overlap_sentences, unit])) > max_chars:
                    overlap_sentences.pop(0)
                current = [*overlap_sentences, unit]
            else:
                current.append(unit)
        if current:
            chunks.append(
                _make_chunk(source, title, section_heading, " ".join(current), chunks)
            )
    return chunks


def _split_long_sentence(sentence: str, max_chars: int) -> list[str]:
    if len(sentence) <= max_chars:
        return [sentence]
    parts: list[str] = []
    current = ""
    for word in sentence.split():
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > max_chars:
            parts.append(current)
            current = word
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts


def _take_overlap(sentences: list[str], overlap: int) -> list[str]:
    if overlap <= 0:
        return []
    kept: list[str] = []
    for sentence in reversed(sentences):
        candidate = [sentence, *kept]
        if len(" ".join(candidate)) <= overlap:
            kept = candidate
        else:
            break
    return kept


def _make_chunk(
    source: str, title: str, heading: str, text: str, existing: list[Chunk]
) -> Chunk:
    section_id = f"{source}#{slugify(heading)}"
    index = sum(1 for c in existing if c.section_id == section_id)
    return Chunk(
        id=f"{section_id}:{index}",
        source=source,
        source_title=title,
        section=heading,
        text=text,
    )
