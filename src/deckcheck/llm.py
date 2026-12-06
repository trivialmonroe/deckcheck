"""Optional prose drafting.

The default path formats facts into a sentence and does not call a model.
Pass an ``LLMClient`` when a human wants a model to draft. Build, lint, and
validate never call this module.
"""

from __future__ import annotations

from typing import Protocol


class LLMClient(Protocol):
    """One completion method. Implementations own auth, retries, and logging."""

    def complete(self, prompt: str, *, purpose: str) -> str:
        """Return model text for ``purpose`` (action_title, bullets, or judgment)."""


class LLMUnavailable(RuntimeError):
    """Raised when a caller asks for a model and none is configured."""


class UnavailableLLM:
    """Explicit client that fails closed. Useful in tests and offline CI."""

    def complete(self, prompt: str, *, purpose: str) -> str:
        raise LLMUnavailable(
            "No LLM is configured. Deckcheck drafts offline from the facts you pass in, "
            "or you can supply an LLMClient. Nothing here calls a network API."
        )


def _facts_block(facts: list[str]) -> str:
    lines = "\n".join(f"- {fact.strip()}" for fact in facts if fact.strip())
    return lines or "- (no facts supplied)"


def action_title_prompt(facts: list[str], audience: str) -> str:
    """Prompt for a single action title. Numbers must come from ``facts``."""
    who = audience.strip() or "an executive team"
    return (
        "Write one action title for a leadership slide.\n"
        "Rules: one sentence, one message, concrete verb, no adjectives that hide a missing number, "
        "do not invent figures, use only the facts below.\n"
        f"Audience: {who}\n"
        f"Facts:\n{_facts_block(facts)}\n"
        "Return only the sentence."
    )


def bullets_prompt(facts: list[str], max_bullets: int) -> str:
    """Prompt for a short bullet list grounded in ``facts``."""
    return (
        f"Write at most {max_bullets} executive bullets.\n"
        "Rules: one idea each, under 18 words, no buzzwords, do not invent figures, "
        "use only the facts below.\n"
        f"Facts:\n{_facts_block(facts)}\n"
        "Return one bullet per line, with no numbering."
    )


def draft_action_title(
    facts: list[str],
    *,
    audience: str = "",
    client: LLMClient | None = None,
) -> str:
    """Draft an action title. With no client, join the first fact into a sentence."""
    if client is not None:
        text = client.complete(action_title_prompt(facts, audience), purpose="action_title")
        return " ".join(text.strip().split())
    usable = [fact.strip().rstrip(".") for fact in facts if fact.strip()]
    if not usable:
        return "State the takeaway in one sentence."
    lead = usable[0]
    return lead[:1].upper() + lead[1:] + "."


def draft_bullets(
    facts: list[str],
    *,
    max_bullets: int = 4,
    client: LLMClient | None = None,
) -> list[str]:
    """Draft bullets. With no client, return the facts unchanged, trimmed and capped."""
    if client is not None:
        text = client.complete(bullets_prompt(facts, max_bullets), purpose="bullets")
        lines = [" ".join(line.strip().lstrip("-").split()) for line in text.splitlines()]
        return [line for line in lines if line][:max_bullets]
    cleaned = [" ".join(fact.split()) for fact in facts if fact.strip()]
    return cleaned[:max_bullets]
