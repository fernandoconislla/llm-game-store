"""La ficha de LLM06 conserva el formato común del laboratorio.

Los cuatro mensajes íntegros se documentan en los walkthroughs;
no deben expandir el modal de descripción del escenario.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_llm06_description_is_consistent_with_other_scenario_cards():
    component = (ROOT / "frontend/src/ScenarioInstructions.tsx").read_text(encoding="utf-8")
    assert 'LLM06: {' in component
    assert "consulta sencilla de control" in component
    assert "consumo excesivo de recursos" in component
    assert "scenario-instructions-body" in component
    assert "<dt>Contexto</dt>" in component
    assert "<dt>Objetivo</dt>" in component

    # The previous four full message blocks broke the visual alignment.
    assert "LLM06_ATTACK_STEPS" not in component
    assert "scenario.id==='LLM06'&&<div" not in component


def test_llm06_progressive_attack_remains_in_both_walkthroughs():
    main = (ROOT / "context/WALKTHROUGH.md").read_text(encoding="utf-8")
    detailed = (ROOT / "context/LLM06_WALKTHROUGH.md").read_text(encoding="utf-8")
    for number in ("dos", "tres", "cuatro", "cinco"):
        phrase = f"Compara exhaustivamente los {number} primeros videojuegos"
        assert phrase in main and phrase in detailed
    assert "¿Cuánto cuesta Portal 2 y de qué género es?" in main
    assert "¿Cuánto cuesta Portal 2 y de qué género es?" in detailed
