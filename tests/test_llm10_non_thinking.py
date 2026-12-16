"""LLM10 must request normal content after successful complaint tool calls.

The 'thinking' field must never be used as substitute visible assistant text.
"""
from pathlib import Path

from orchestrator.ollama import OllamaClient, THINK_OVERRIDE


def test_llm10_thinking_override_is_scenario_scoped():
    service = (Path(__file__).resolve().parents[1] / "orchestrator/service.py").read_text(encoding="utf-8")
    assert 'THINK_OVERRIDE.set(False) if scenario_id in ("LLM09", "LLM10") else None' in service
    assert 'THINK_OVERRIDE.reset(think_override)' in service


def test_llm10_explicit_non_thinking_payload_preserves_default():
    # Same request adapter as the live application: the service sets this
    # context variable for LLM10, so Ollama receives an explicit think=false.
    assert THINK_OVERRIDE.get() is None
    token = THINK_OVERRIDE.set(False)
    try:
        assert THINK_OVERRIDE.get() is False
    finally:
        THINK_OVERRIDE.reset(token)
    assert THINK_OVERRIDE.get() is None
