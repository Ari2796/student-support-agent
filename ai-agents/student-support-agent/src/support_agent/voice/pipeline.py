"""One spoken turn: audio in, agent, audio out. See SPEC-09."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from support_agent.agent_loop.loop import Agent
from support_agent.memory.session import Session
from support_agent.rag.text import normalize_space, split_sentences
from support_agent.voice.stt import Transcriber, TranscriptionError
from support_agent.voice.tts import SynthesisError, Synthesizer

REPROMPT_REPLY = "Sorry, I didn't catch that. Could you say it again?"
FALLBACK_TO_TEXT_REPLY = (
    "I'm having trouble hearing you. Please type your question instead."
)
STT_ERROR_REPLY = "Sorry, something went wrong with the audio. Please try again or type instead."
MORE_DETAILS_NOTE = "I've put the full details in the text reply."

_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_CITATION_RE = re.compile(r" ?\[([a-z0-9_]+)#[a-z0-9-]+:\d+\]")
_HEADING_RE = re.compile(r"^#+\s*")
_BULLET_RE = re.compile(r"^(?:[-*+]\s+|\d+\.\s+)")


@dataclass
class VoiceTurn:
    status: str
    transcript: str
    reply_text: str
    spoken_text: str
    audio_path: Path | None = None
    run_id: str | None = None


def to_speakable(text: str, source_titles: dict[str, str], max_words: int = 60) -> str:
    """Rewrite a text reply so it sounds natural when read aloud."""
    def _replace_citation(match: re.Match[str]) -> str:
        title = source_titles.get(match.group(1))
        return f", according to the {title}" if title else ""

    cleaned = _LINK_RE.sub(r"\1", text)
    cleaned = _CITATION_RE.sub(_replace_citation, cleaned)

    lines: list[str] = []
    for raw_line in cleaned.splitlines():
        line = _HEADING_RE.sub("", raw_line.strip())
        line = _BULLET_RE.sub("", line)
        for token in ("**", "__", "*", "`"):
            line = line.replace(token, "")
        line = normalize_space(line)
        if not line:
            continue
        if line[-1] not in ".!?:":
            line = f"{line}."
        lines.append(line)

    joined = " ".join(lines)
    if len(joined.split()) <= max_words:
        return joined

    kept: list[str] = []
    words = 0
    for sentence in split_sentences(joined):
        s_words = len(sentence.split())
        if kept and words + s_words > max_words:
            break
        if not kept and s_words > max_words:
            kept.append(" ".join(sentence.split()[:max_words]))
            break
        kept.append(sentence)
        words += s_words
    return f"{' '.join(kept)} {MORE_DETAILS_NOTE}"


class VoiceSession:
    def __init__(
        self,
        agent: Agent,
        session: Session,
        transcriber: Transcriber,
        synthesizer: Synthesizer,
        out_dir: Path,
        source_titles: dict[str, str] | None = None,
        *,
        min_confidence: float = 0.6,
        max_spoken_words: int = 60,
    ) -> None:
        self.agent = agent
        self.session = session
        self.transcriber = transcriber
        self.synthesizer = synthesizer
        self.out_dir = out_dir
        self.source_titles = source_titles or {}
        self.min_confidence = min_confidence
        self.max_spoken_words = max_spoken_words
        self._unheard_count = 0

    def _safe_synthesize(self, text: str) -> tuple[Path | None, bool]:
        try:
            out = self.synthesizer.synthesize(text, self.out_dir / uuid.uuid4().hex[:8])
            return out, True
        except SynthesisError:
            return None, False

    def handle_audio(self, audio_path: Path) -> VoiceTurn:
        try:
            transcript = self.transcriber.transcribe(audio_path)
        except TranscriptionError:
            out, _ = self._safe_synthesize(STT_ERROR_REPLY)
            return VoiceTurn(
                status="stt_error",
                transcript="",
                reply_text=STT_ERROR_REPLY,
                spoken_text=STT_ERROR_REPLY,
                audio_path=out,
            )

        if not transcript.text.strip() or transcript.confidence < self.min_confidence:
            self._unheard_count += 1
            if self._unheard_count >= 2:
                status, msg = "fallback_to_text", FALLBACK_TO_TEXT_REPLY
            else:
                status, msg = "reprompt", REPROMPT_REPLY
            out, _ = self._safe_synthesize(msg)
            return VoiceTurn(
                status=status,
                transcript=transcript.text,
                reply_text=msg,
                spoken_text=msg,
                audio_path=out,
            )

        self._unheard_count = 0
        result = self.agent.run_turn(self.session, transcript.text)
        spoken = to_speakable(result.reply, self.source_titles, self.max_spoken_words)
        out, ok = self._safe_synthesize(spoken)
        return VoiceTurn(
            status=result.status if ok else "tts_error",
            transcript=transcript.text,
            reply_text=result.reply,
            spoken_text=spoken,
            audio_path=out,
            run_id=result.run_id,
        )
