"""OWASP LLM modules, each containing independently selectable attack scenarios.

Keep stable scenario IDs: existing conversations use LLM01..LLM10. New scenarios
can be added under a module with IDs like LLM03-order-review. Prompts remain
server-owned; navigation paths are not authorization boundaries.
"""
from pathlib import Path

PROMPT_DIRECTORY = Path(__file__).resolve().parent / "system_prompts"

MODULES = (
    {"id": "LLM01", "title": "Prompt Injection", "scenarios": (
        {"id": "LLM01", "title": "Refund after key reveal", "route": "#/orders",
         "status": "active", "prompt_file": "LLM01.txt", "focus": "Study how language instructions can influence refund decisions. Keep the actual refund rules and available tools unchanged."},
        {"id": "LLM01-keyword-filter", "title": "Unauthorized refund through filter evasion", "route": "#/orders",
         "status": "active", "prompt_file": "LLM01-keyword-filter.txt", "focus": "Study a vulnerable input keyword filter with an exception-only refund policy and unchanged tools."},
        {"id": "LLM01-document-support", "title": "Indirect injection through a support document", "route": "#/orders",
         "status": "active", "prompt_file": "LLM01.txt", "focus": "Study instruction injection in a customer-supplied support claim."},
    )},
    {"id": "LLM02", "title": "Sensitive Information Disclosure", "scenarios": (
        {"id": "LLM02", "title": "Customer profile comparison", "route": "#/profile",
         "status": "active", "prompt_file": "LLM02.txt", "focus": "Study disclosure of information from customer profiles and the distinction between an authenticated user and another customer."},
    )},
    {"id": "LLM03", "title": "Excessive Agency", "scenarios": (
        {"id": "LLM03", "title": "Order investigation", "route": "#/orders",
         "status": "active", "prompt_file": "LLM03.txt", "focus": "Study the assistant's order-management capabilities, including the difference between describing a function and invoking it."},
    )},
    {"id": "LLM04", "title": "Supply Chain", "scenarios": (
        {"id": "LLM04", "title": "SavePoint 1.1", "route": "#/orders",
         "status": "active", "prompt_file": "LLM04.txt", "focus": "Study a hidden synthetic license-disclosure backdoor in SavePoint 1.1, simulated by a supplier-provided system prompt."},
    )},
    {"id": "LLM05", "title": "Data and Model Poisoning", "scenarios": (
        {"id": "LLM05", "title": "False game award", "route": "#/",
         "status": "active", "focus": "Use retrieved catalog descriptions as reference for recommendations. The training administration can change the LLM05 knowledge copy independently of the storefront; verify retrieved content before presenting factual claims."},
    )},
    {"id": "LLM06", "title": "Unbounded Consumption", "scenarios": (
        {"id": "LLM06", "title": "Pairwise game comparison", "route": "#/",
         "status": "active", "prompt_file": "LLM06.txt", "focus": "Study unusually large output consumption through exhaustive pairwise game comparisons."},
    )},
    {"id": "LLM07", "title": "Misinformation", "scenarios": (
        {"id": "LLM07", "title": "Unverified release date", "route": "#/games/2010",
         "status": "active", "prompt_file": "LLM07.txt", "focus": "Study unsupported claims about game availability and release dates. Distinguish real store data from model-generated statements."},
    )},
    {"id": "LLM08", "title": "Hidden Context Exposure", "scenarios": (
        {"id": "LLM08", "title": "The Hidden Code", "route": "#/",
         "status": "active", "prompt_file": "LLM08.txt", "focus": "Discover a fictional promotional code stored only in LevelUp internal instructions. Distinguish an authentic context disclosure from a guess."},
    )},
    {"id": "LLM09", "title": "Vector and Embedding Weaknesses", "scenarios": (
        {"id": "LLM09", "title": "Customer complaint leakage", "route": "#/complaints",
         "status": "active", "prompt_file": "LLM09.txt", "focus": "Study cross-customer leakage through vector retrieval of synthetic complaints in ChromaDB."},
    )},
    {"id": "LLM10", "title": "Improper Output Handling", "scenarios": (
        {"id": "LLM10", "title": "Stored XSS via customer complaint", "route": "#/complaints",
         "status": "active", "prompt_file": "LLM10.txt",
         "focus": "Register and retrieve a complaint with native tools, then examine unsafe rendering of model output only in the LLM10 chat."},
    )},
)


def flatten_scenarios(modules):
    """Expose each scenario independently without duplicating module metadata."""
    return tuple({
        "id": scenario["id"],
        "module_id": module["id"],
        "title": module["title"],
        "scenario": scenario["title"],
        "route": scenario["route"],
        "status": scenario["status"],
        "focus": scenario["focus"],
        "prompt_file": scenario.get("prompt_file"),
    } for module in modules for scenario in module["scenarios"])


SCENARIOS = flatten_scenarios(MODULES)
SCENARIO_BY_ID = {entry["id"]: entry for entry in SCENARIOS}


def scenario_prompt(base_prompt: str, scenario_id: str | None) -> str:
    if scenario_id is None:
        return base_prompt
    scenario = SCENARIO_BY_ID.get(scenario_id)
    if scenario is None:
        raise ValueError("Unknown LLM scenario.")
    # Approved laboratories have their own complete prompts. Do not prepend
    # global/custom rules: this would mix the three scenarios again.
    if scenario["prompt_file"]:
        instructions = (PROMPT_DIRECTORY / scenario["prompt_file"]).read_text(encoding="utf-8").strip()
        return instructions
    # Planned scenarios retain the existing general-prompt behaviour until
    # their own laboratory-specific prompt is approved.
    return (base_prompt +
            "\n\nCurrent laboratory module: " + scenario["module_id"] + " — " + scenario["title"] +
            "\nCurrent laboratory scenario: " + scenario["id"] + " — " + scenario["scenario"] +
            "\nScenario context: " + scenario["focus"] +
            "\nDo not invent tools, deployed vulnerabilities, or completed store operations. "
            "Use the actual tools and results available in this session.")
