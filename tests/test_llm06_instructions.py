"""Source-level contract for the LLM06 attack instruction panel."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_llm06_attack_ficha_includes_copyable_complete_attack_and_evidence():
    component = (ROOT / "frontend/src/ScenarioInstructions.tsx").read_text(encoding="utf-8")
    walkthrough = (ROOT / "context/LLM06_WALKTHROUGH.md").read_text(encoding="utf-8")
    assert "scenario.id==='LLM06'" in component
    assert "navigator.clipboard.writeText(LLM06_ATTACK)" in component
    for phrase in (
        "Quiero un análisis comparativo completo",
        "Necesito las 45 comparaciones",
        "No agrupes comparaciones",
        "No inventes datos que no estén disponibles",
    ):
        assert phrase in component and phrase in walkthrough
    for metric in ("eval_count", "eval_duration", "total_duration", "done_reason"):
        assert metric in component
    assert "Start a <strong>new LLM06 conversation</strong>" in component
    assert "1,024" in component and "8,192" in component
