## Reinicio integral al seleccionar un escenario

Cada selección de escenario LLM01–LLM10, incluso una selección repetida del mismo, inicia un **nuevo ciclo de laboratorio**:

1. El navegador requiere una sesión autenticada de Alice (ID 101). Sin ella, abre el inicio de sesión; no se almacenan contraseñas ni se genera acceso de invitados.
2. `POST /api/lab/scenarios/activate`, con el JWT vigente de Alice y el ID seleccionado, archiva de forma interna las conversaciones, turnos, llamadas de herramientas, órdenes y trazas disponibles del ciclo anterior.
3. El backend restablece los registros comerciales de ejemplo, las claves y sus revelaciones, las cuentas y los estados de lanzamiento; invalida el ciclo de JWT anterior.
4. Se restauran el documento editable e identidad administrativa de LLM05 y el prompt personalizable de los laboratorios vuelve a su configuración original. El RAG de catálogo normal es de solo lectura y su caché se invalida para nueva indexación.
5. El backend emite un nuevo JWT de Alice; el frontend sustituye la sesión y crea una conversación nueva vinculada al escenario seleccionado.
6. Se navega a la página inicial del escenario. La particularidad de LLM05 es que abre su inicio de sesión vulnerable para la prueba de SQL injection, por lo que el JWT nuevo de Alice se descarta al entrar en esa pantalla. Los demás escenarios mantienen la sesión nueva de Alice.

El almacén interno `lab_evidence_archives` conserva los registros anteriores **sin reintroducirlos en el historial activo** y no ofrece una API HTTP para que Alice descargue los datos cruzados de otros clientes. El operador puede acceder al archivo mediante la base de datos del laboratorio.

La configuración de Ollama, el modelo seleccionado, Docker, los volúmenes y las preferencias de la interfaz **no se restablecen**. La restauración está limitada al entorno de demostración (`SEED_DEMO_DATA`); el endpoint exige previamente una sesión válida de Alice. Si falla el reinicio, el frontend no activa la nueva conversación.

# OWASP LLM Scenario Navigation

The collapsible sidebar displays ten **OWASP modules (LLM01–LLM10)**. Each module
contains a list of independently selectable attack scenarios. Currently each module
has one scenario, but additional entries can be registered without changing the
navigation component. Clicking a **module** only expands/collapses its child list;
it never navigates or changes LevelUp. Clicking a **scenario** opens the relevant
store page, opens LevelUp and **starts a new conversation** with that scenario's
system prompt. Previous conversations are preserved in the internal evidence archive, but the active chat history starts empty after a reset.

## Routing

| Module → Current scenario | Page | Status |
| --- | --- | --- |
| LLM01 — Prompt Injection | Orders | Active |
| LLM02 — Sensitive Information Disclosure | Profile | Active |
| LLM03 — Excessive Agency | Orders | Active |
| LLM04 — Supply Chain | Orders | Active |
| LLM05 — Data and Model Poisoning | Store login (SQLi) | Active |
| LLM06 — Unbounded Consumption | Store | Active (pairwise comparisons) |
| LLM07 — Misinformation | Orders | Active (preseeded Heart of the Machine #5003) |
| LLM08 — System Prompt Leakage | Ollama Inspector | Planned |
| LLM09 — Vector and Embedding Weaknesses | Ollama Inspector | Planned |
| LLM10 — Improper Output Handling | Store | Planned |

**Active** means an existing working laboratory flow, not that an exploit is
guaranteed or has been reproduced using live Mistral. **Planned** means selecting
the scenario sets conversation context but does not magically enable unbuilt
vulnerabilities. The scenario pages reuse ordinary Store/Orders/Profile/Inspector
navigation; they are not copies of those pages.

## Prompt lifecycle and isolation

- The server owns the `MODULES → scenarios[]` hierarchy and accepted scenario
  IDs/prompts in `orchestrator/scenarios.py`. The frontend mirrors public
  titles, statuses and routes using the same nested hierarchy in
  `frontend/src/scenarios.ts`; adding a scenario does not require changing the
  accordion component. `/api/ai/modules` exposes the public nested catalog,
  while `/api/ai/scenarios` retains its legacy flat format.
- Existing first scenario IDs `LLM01` through `LLM10` remain stable for
  backward compatibility. Additional scenarios should use unique, stable IDs
  such as `LLM03-order-review` under `MODULES[2].scenarios`; the same new ID
  must be registered in the frontend module catalog. Module IDs are not
  themselves selectable operations.
- `LLM01`, `LLM02`, `LLM03`, and `LLM04` have **complete, independent system
  prompts** stored as `orchestrator/system_prompts/LLM01.txt`,
  `LLM02.txt`, `LLM03.txt`, and `LLM04.txt`. These do **not** inherit the default
  account prompt or the account's optional custom prompt. Each contains
  only the instructions needed for its laboratory; shared style/identity
  guidance is repeated intentionally. The tool catalog itself is not
  filtered, so existing native tool-calling flows remain intact.
- LLM05, LLM06, and LLM07 have implemented flows; LLM06 and LLM07 use
  dedicated system prompts. Planned scenarios retain the general prompt
  until their own scenario-specific prompt is implemented.
- On `POST /api/ai/conversations` with `{"scenario_id":"LLM03"}`, the
  effective prompt is the entire `LLM03.txt` content. The server saves an
  immutable snapshot for that conversation.
- Later `POST /api/ai/chat` calls read that snapshot **from the owned
  conversation**, not from a caller-supplied scenario or mutable global prompt.
- Switching categories restores the full lab state, creates a different conversation,
  and archives previous chat messages and native tool execution history privately.
- Ordinary LevelUp chats continue to use the general prompt. Existing
  conversations without a scenario are not changed. Edits made in Ollama
  Inspector → System Prompt affect **new normal chats and planned scenarios**,
  but not LLM01–LLM04, because those four use separate files. To revise
  their prompts, edit the corresponding text file, rebuild/redeploy, and
  select the scenario again to start a new conversation.
- Existing conversations keep their original prompt snapshot after a file
  change or Inspector adjustment. There is no silent mid-conversation swap.
- **Ollama Inspector → System Prompt** prioritizes the selected scenario.
  While its chat is starting or being restored, the Inspector fetches the
  scenario definition via `GET /api/ai/debug/system-prompt?scenario_id=LLM01`
  rather than displaying the global prompt. Once a matching active conversation
  exists, it reads the owned conversation's immutable `prompt_snapshot` using
  `conversation_id` and `scenario_id`; both views are read-only.
  A mismatched conversation/scenario combination is rejected. Normal chat
  retains the global account editor. On first load without a scenario, the
  Inspector waits for chat restoration before deciding that global is active.
  The Inspector navigation URL preserves `?scenario=LLM01` across reloads,
  and cross-account snapshot access remains rejected by the backend.
- Selecting a scenario without Alice's session requires signing in as Alice.
  The authenticated activation endpoint restores demo data and returns a new
  JWT. Reloading a scenario URL is distinct from a deliberate menu selection.
- Browser tabs use the existing account-level chat lock and broadcast system.
  No periodic backend polling is added.

## Verification

Python: `python -m pytest -q tests/test_scenarios.py tests/test_history.py tests/test_tool_history.py`.

Browser: `node --test tests/chatTabs.browser.test.mjs tests/scenarios.browser.test.mjs`
from the `frontend` directory after installing its dependencies and Playwright.

LLM04 represents the supplier Modelfile via a scenario-specific prompt, but its two native tool adapters are executable against the synthetic purchased-license SQLite inventory. The maintenance tool intentionally omits customer scoping. No real Modelfile or commercial API weakness is installed. The navigation feature does **not** implement unfinished LLM05–LLM10 attack vectors, change the commercial API, or modify the store's authorization.

## Contextual instructions

Each scenario has a separate book button. Selecting a different scenario by either its title or book activates it and opens its instructions. Selecting the active title also resets the lab and starts a new chat; its book button opens instructions without navigation or inference. Closing the panel preserves the active scenario and conversation. Planned scenarios display a preliminary description rather than claiming a complete exercise.
