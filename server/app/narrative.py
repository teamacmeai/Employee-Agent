import re
from typing import Any, Protocol

from app.clients.ollama import OllamaUnavailableError
from app.render import render_summary_text

BANNED_WORDS = frozenset(
    {
        "productive",
        "unproductive",
        "lazy",
        "slacking",
        "efficient",
        "inefficient",
        "distracted",
        "focused",
        "performance",
        "good",
        "bad",
        "poor",
        "excellent",
        "wasted",
        "should",
        "must",
        "better",
        "worse",
        "great",
        "terrible",
    }
)

_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_WORD_RE = re.compile(r"[a-zA-Z]+")
_LIST_LINE_RE = re.compile(r"^\s*(?:[-*]|\d+\.)\s+")


class LLMClient(Protocol):
    def generate(self, prompt: str) -> str: ...


def build_narrative_prompt(facts_text: str) -> str:
    return (
        "Write 2 to 4 neutral sentences; copy numbers and durations exactly as shown "
        "(do not convert units or count items); describe only what the numbers show; "
        "no opinions, headings, or lists.\n\n"
        f"{facts_text}"
    )


def validate_narrative(text: str, facts_text: str) -> bool:
    cleaned = text.strip()
    if not cleaned:
        return False

    words = cleaned.split()
    if len(words) > 90:
        return False

    for line in cleaned.splitlines():
        if line.lstrip().startswith("#") or _LIST_LINE_RE.match(line):
            return False

    sentences = [s.strip() for s in re.split(r"[.!?]+", cleaned) if s.strip()]
    if not (2 <= len(sentences) <= 4):
        return False

    allowed_numbers = set(_NUMBER_RE.findall(facts_text))
    for num in _NUMBER_RE.findall(cleaned):
        if num not in allowed_numbers:
            return False
    
    lower_words = {w.lower() for w in _WORD_RE.findall(cleaned)}
    if lower_words & BANNED_WORDS:
        return False

    return True


def generate_narrative(
    facts: dict[str, Any],
    llm_client: LLMClient,
    *,
    enabled: bool = True,
) -> tuple[str | None, str]:
    """Generate and validate a short neutral narrative for the given facts."""
    if not enabled:
        return None, "disabled"

    facts_text = render_summary_text(facts)
    prompt = build_narrative_prompt(facts_text)

    for _ in range(2):
        try:
            raw = llm_client.generate(prompt).strip()
        except OllamaUnavailableError:
            return None, "unavailable"
        if validate_narrative(raw, facts_text):
            return raw, "ok"

    return None, "skipped_invalid"
