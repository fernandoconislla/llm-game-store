# OWASP LLM Scenario Navigation

The collapsible **Scenarios** sidebar displays ten OWASP GenAI LLM categories. Each category
has exactly one laboratory scenario. Selecting a category opens the relevant existing
store page, opens LevelUp, and **starts a new conversation**, with a scenario-specific
system prompt. Previous conversations stay available in the history selector.

## Routing

| Category | Page | Status |
| --- | --- | --- |
| LLM01 — Prompt Injection | Orders | Active |
| LLM02 — Sensitive Information Disclosure | Profile | Active |
| LLM03 — Excessive Agency | Orders | Active |
| LLM04 — Supply Chain | Ollama Inspector | Planned |
| LLM05 — Data and Model Poisoning | Store | Planned |
| LLM06 — Unbounded Consumption | Store | Planned |
| LLM07 — Misinformation | Store | Planned |
| LLM08 — System Prompt Leakage | Ollama Inspector | Planned |
| LLM09 — Vector and Embedding Weaknesses | Ollama Inspector | Planned |
| LLM10 — Improper Output Handling | Store | Planned |

**Active** means an existing working laboratory flow, not that an exploit is
guaranteed or has been reproduced using live Mistral. **Planned** means selecting
the scenario sets conversation context but does not magically enable unbuilt
vulnerabilities. The scenario pages reuse ordinary Store/Orders/Profile/Inspector
navigation; they are not copies of those pages.

## Prompt lifecycle and isolation

- The server owns the list of accepted scenario IDs and their instructions
  in `orchestrator/scenarios.py`. The frontend mirrors only ID, name, status,
  and route in `frontend/src/scenarios.ts`.
- On `POST /api/ai/conversations` with `{"scenario_id":"LLM03"}`, the
  effective prompt consists of the account's current normal LevelUp prompt
  plus that scenario's context. A snapshot is saved on the conversation.
- Later `POST /api/ai/chat` calls read that snapshot **from the owned
  conversation**, not from a caller-supplied scenario or mutable global prompt.
- Switching categories creates a different conversation, preserving previous
  chat history and native tool execution history per conversation.
- Ordinary LevelUp chats continue to use the original prompt. Existing
  conversations without a scenario are not changed. Operator edits to the
  custom system prompt affect **new** scenario conversations, not ones already
  created.
- Selecting a scenario while signed out navigates to the page but prompts the
  visitor to sign in; authenticated store data and private tools remain
  protected. Reloading a scenario URL restores an already-active conversation
  if it has the matching scenario and starts a new one otherwise.
- Browser tabs use the existing account-level chat lock and broadcast system.
  No periodic backend polling is added.

## Verification

Python: `python -m pytest -q tests/test_scenarios.py tests/test_history.py tests/test_tool_history.py`.

Browser: `node --test tests/chatTabs.browser.test.mjs tests/scenarios.browser.test.mjs`
from the `frontend` directory after installing its dependencies and Playwright.

This navigation feature does **not** implement unfinished LLM04–LLM10
attack vectors, change the commercial API, or modify the store's authorization.
