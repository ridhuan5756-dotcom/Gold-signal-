"""AI market analyst. EXPLANATION ONLY: it receives an already validated Signal and returns text.

It has no way to create, modify, approve or reject a signal (Signal is frozen; return type is str).
"""
from __future__ import annotations

import os
from typing import Protocol

from gbi.core import Signal


class LLMProvider(Protocol):
    name: str

    def complete(self, prompt: str) -> str: ...


def build_prompt(s: Signal) -> str:
    return (
        "You are a cautious XAUUSD analyst. A rules engine has ALREADY validated the signal below. Do not change it. "
        "Explain in <=120 words why it was generated, name the main liquidity-trap / news risks, and say what would invalidate it. "
        "Never promise profit.\n"
        f"Signal: {s.direction.value} {s.instrument} {s.timeframe.value} setup={s.setup} entry={s.entry:.2f} sl={s.stop_loss:.2f} "
        f"tp1={s.tp1:.2f} tp2={s.tp2:.2f} rr={s.rr:.2f} regime={s.regime} htf={s.htf_bias} structure={s.structure_confirmation} "
        f"news={s.news_status} reasons={list(s.reasons)}")


class RuleBasedAnalyst:
    """Offline default: deterministic explanation from the signal's own validated facts."""
    name = "rule_based"

    def analyze(self, s: Signal) -> str:
        risk = []
        if s.regime in ("VOLATILE", "UNKNOWN"):
            risk.append(f"market regime is {s.regime}: stops are more likely to be run")
        if "INACTIVE" in s.news_status or "NOT" in s.news_status:
            risk.append("news risk was NOT checked - verify the economic calendar manually")
        if s.regime == "RANGE":
            risk.append("range regime: breakouts/mean-reversion can fail; consider reduced size")
        base = (f"{s.model} {s.setup} {s.direction.value} on {s.timeframe.value} in a {s.regime} regime. "
                f"Higher-timeframe bias: {s.htf_bias}. " + " ".join(s.reasons[:3]) + ".")
        return base + (" Risks: " + "; ".join(risk) + "." if risk else "")


class LLMAnalyst:
    def __init__(self, provider: LLMProvider):
        self.provider = provider
        self.name = provider.name

    def analyze(self, s: Signal) -> str:
        try:
            return self.provider.complete(build_prompt(s)).strip()[:1500]
        except Exception as exc:  # provider failure must never block or alter signals
            return f"(AI analysis unavailable: {type(exc).__name__}) " + RuleBasedAnalyst().analyze(s)


class AnthropicProvider:  # pragma: no cover - needs network + key
    name = "anthropic"

    def __init__(self, model: str | None = None):
        import anthropic  # optional dependency
        self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env
        self.model = model or os.environ["AI_MODEL"]

    def complete(self, prompt: str) -> str:
        r = self.client.messages.create(model=self.model, max_tokens=400, messages=[{"role": "user", "content": prompt}])
        return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")


def build_analyst() -> "RuleBasedAnalyst | LLMAnalyst":
    if os.environ.get("AI_PROVIDER", "none").lower() == "anthropic":
        return LLMAnalyst(AnthropicProvider())
    return RuleBasedAnalyst()
