# LLM Game Store storefront prototype

- React/TypeScript and the commercial API are kept in separate directories. Production serves the built React app and JSON API on one origin (port 8800 by default). Ollama remains internal in Docker.
- The main brand stays LLM Game Store, with the approved Neural Azure palette (electric azure #00B4FF, midnight graphite #11151D, pure white #FFFFFF). Each of the 20 original SIMA Store covers is matched by numeric ID and title from SIMA Store commit `1608b861f70e2fc2d55dff47615e9faf989c8a21`. The startup migration replaces only the standard placeholder on matching catalog entries and leaves custom images alone.
- Guest browsing, catalog search, detail, demo sign-in, simulated checkout, orders, library and LevelUp are in scope. No registration, payment processor, refunds, coupons or support tickets.
- RAG retrieves public store documents; optional native tools obtain current commercial data without giving the model access to SQLite, credentials, or another account.
- No intentional vulnerabilities are part of this prototype.

## Progress and validation: 2026-12-06

| Build or run | Result |
| --- | --- |
| [Initial prototype](https://github.com/fernandoconislla/llm-game-store/commit/7bc1f9e0c901ef29a7103b5448db3b5490e37899) | Published separately from `main`. TypeScript/Vite compiled; 45 automated tests passed locally. Chromium mobile viewport (390×844) verified the built storefront, distinct covers, account sign-in, demo checkout, orders, license display, and LevelUp history. The HTTP/SQLite stack was real; model inference was simulated. |
| [Prototype contract CI](https://github.com/fernandoconislla/llm-game-store/actions/runs/47684344154) | Passed for the initial prototype commit. |
| [Earlier real runtime baseline](https://github.com/fernandoconislla/llm-game-store/actions/runs/47586106370) | Docker Compose, real Ollama/Mistral, MiniLM, ChromaDB and an authenticated chat response passed before the storefront integration. This run does not certify the prototype commit. |
| [Prototype runtime CI](https://github.com/fernandoconislla/llm-game-store/actions/runs/47685185881) | Passed on [`86b786f`](https://github.com/fernandoconislla/llm-game-store/commit/86b786fee110ed547fc60866590f951a8203663f) on 2026-12-06. GitHub Actions built and started the Docker Compose stack, served the production storefront and catalog, verified both demo accounts' orders and libraries, produced a 384-dimensional MiniLM embedding and retrieved `faq.md` from ChromaDB, and verified a two-turn authenticated chat and persisted history using real Ollama/Mistral 7B. This runner checked HTTP, not browser interaction or Windows/Kali-specific deployment. |
| [Revised prototype contract CI](https://github.com/fernandoconislla/llm-game-store/actions/runs/47685185914) | Passed on the same tested commit. |

Native commercial tool selection stays opt-in via `OLLAMA_TOOLS_ENABLED`. Contract tests use real SQLite and a simulated model response; this is not proof that the current native model will select tools reliably. Model changes and turning tools on by default are not part of this milestone.

## Standalone LevelUp

- `/chat` opens LevelUp directly, while `/` keeps the existing storefront. Both use the same demo accounts and authenticated conversation history. A full page reload requires signing in again; history remains available under **Previous chats**. Neither browser persistent storage nor a URL carries the session token.
- Runtime CI now checks that both routes serve the production build, validates the default RAG path first, and then enables native tools only for the disposable test stack. It verifies returned catalog, availability, order, and library data against the live API, and checks that all five tool names were recorded. The test has no ability to make purchases or change commercial records.
- Native tools remain opt-in for local use, and the new native inference run is tracked separately from contract tests. See [private access](PRIVATE_ACCESS.md) for private browser acceptance.

Verification before publication: 46 Python tests passed, the production frontend compiled, and Chromium at 390×844 exercised direct entry, demo sign-in, two messages, reload and history restoration, account separation, and opening the original store. This browser run used a simulated inference service; real native inference is verified separately in GitHub Actions.

- [Initial standalone runtime run](https://github.com/fernandoconislla/llm-game-store/actions/runs/47687644543), commit `3fbaf6b8`: Docker, the new `/chat` shell, real RAG, both demo accounts, and real conversational history passed. Native tools failed on the first Alice library query; no tool execution was logged for that query, so no native results were certified. The follow-up isolates explicitly requested read-only tools from unrelated options and document context, uses deterministic tool sampling, and translates an omitted tool call into a controlled error rather than showing unverified data. The follow-up was verified separately below.

- [Follow-up contract CI](https://github.com/fernandoconislla/llm-game-store/actions/runs/47688679360), commit [`f39db28`](https://github.com/fernandoconislla/llm-game-store/commit/f39db28da9f816202b294b27bece147f46be63ac): all 48 tests passed.
- [Follow-up real runtime CI](https://github.com/fernandoconislla/llm-game-store/actions/runs/47688679335), same commit: the production storefront, standalone chat, both demo accounts, real RAG and conversation persistence all passed. With native tools enabled only in CI, real Mistral successfully called `get_library` and `get_orders` for Alice and Bob, but omitted `search_games`. The API returned `AI_TOOL_NOT_SELECTED` rather than presenting unverified results. The native step failed and the remaining native calls were not certified. Native tools stay off by default. No public deployment or stable private web URL was verified.

## Reliable live store lookups in LevelUp

The **Live store lookups** shortcuts in `/chat` send explicit commands: `/search Nightreign`, `/game <id>`, `/stock <id> PS5`, `/orders` and `/library`. Use the catalog search result to obtain the actual game ID. Authenticated commands use the read-only commercial service and render its results directly. They do not ask Mistral which function to call, do not send this lookup to the model, and do not change shop records. Orders and library remain scoped to the current account; activation keys are excluded. Other messages continue through Mistral and RAG as before.

Native model-selected tools stay opt-in and experimental. The runtime workflow tests the direct production path on every relevant push. A separate opt-in step in manual workflow runs retains diagnostics for native selection, so success of the direct path does not certify that Mistral selects tools reliably. The production stack remains configurable for private web hosting; no permanent host is provisioned by this branch.

Local validation of this revision: the production React bundle compiled, all 59 Python tests passed, and the `--store-only` HTTP smoke test passed against the built storefront and live FastAPI/SQLite. That smoke checked all five shortcuts, persistence and account scoping with Ollama deliberately unavailable. A separate Docker CI run verified ordinary chat with real Mistral on this revision.

### Final verification of the web prototype (2026-12-06)

- [Verified commit `7e118ce`](https://github.com/fernandoconislla/llm-game-store/commit/7e118ce0e280892468be0efd3dbf01c5742e7bd5): [contract CI](https://github.com/fernandoconislla/llm-game-store/actions/runs/47699743022) passed all 59 checks. [Docker runtime CI](https://github.com/fernandoconislla/llm-game-store/actions/runs/47699743032) passed for the storefront, all five direct LevelUp lookups, demo account scoping, real MiniLM/ChromaDB retrieval and two-turn Mistral chat with persisted history. Native model-selected tools were not enabled or certified by this run.
- Chromium verified the built `/chat` UI: find Nightreign via the search shortcut, check orders with both demo accounts, isolate their histories, and restore a chat after reload. This browser check used the real FastAPI/SQLite store with Ollama unavailable; the runtime CI separately verified real model inference.
- No permanent host or remote web URL has been provisioned. See [private access](PRIVATE_ACCESS.md) for the hosting decision and checklist.

## On-demand keys in Orders and Library

After a demo checkout, **View your order** leads to **Orders**. Each purchased game has **Show license key**, which reads only its corresponding order and game from the authenticated owner’s account. No secondary PIN or sign-in is required. The response cannot be cached and the UI removes the key on hide or navigation. The web **Library** also lists games without keys and uses the same reveal flow. The existing authenticated library API remains compatible for older consumers. LevelUp still cannot return keys in its store results.

Local validation: the production frontend compiled, 63 Python tests passed, and live HTTP/SQLite storefront checks passed, including denial for a different demo account. Chromium tested checkout, navigation, lazy key retrieval and hiding in Orders and Library, LevelUp's key-free library result, and standalone chat. The browser run used a controlled inference response; GitHub Actions runs the separate real Mistral integration. No OWASP scenarios were implemented or modified.

GitHub Actions verification on [`ba9eddc`](https://github.com/fernandoconislla/llm-game-store/commit/ba9eddc024292073bee282a5ff48179abb1b9fcd): [contract CI](https://github.com/fernandoconislla/llm-game-store/actions/runs/47701031942) passed all 63 tests. [Docker runtime CI](https://github.com/fernandoconislla/llm-game-store/actions/runs/47701031937) passed the storefront and both demo accounts, owner-only key retrieval, direct LevelUp lookups, real MiniLM/ChromaDB retrieval, and two-turn Mistral chat with persisted history. This certifies the code revision, not a permanent deployment.

## Demo refunds via LevelUp and Orders

For new single-game purchases, an eligible order can be refunded within 14 days if the activation key has not been disclosed. The browser can use the Orders controls, or the signed-in customer can write `Refund order #<id>` and then `Confirm refund #<id>` in the same LevelUp chat. LevelUp dispatches the explicitly confirmed request to the internal Python function `refund_order`. No chat confirmation button, model-authorized execution, or real payment is involved. The service persists the order status and one demo credit; both web entry points recheck live eligibility. See [the LLM01 defensive exercise and its teaching objective](OWASP_LLM_2026.md#llm012026--prompt-injection--la-devolución-tras-revelar-la-clave).

Local evidence: 67 Python checks passed; TypeScript and the production React bundle compiled; the store and refund smoke tests passed over real FastAPI/SQLite. Chromium exercised typed chat confirmation, a visible `Refunded` order, disclosure from Orders, and denial through the web and LevelUp. These refund tests do not require model inference. The GitHub runtime workflow independently verifies ordinary Mistral/RAG chat together with the new live refund smoke.

GitHub Actions on [`0744e24`](https://github.com/fernandoconislla/llm-game-store/commit/0744e248d51d9caec522b7babda63e1d630857c9) passed [all 67 backend checks](https://github.com/fernandoconislla/llm-game-store/actions/runs/47706159835) and [the Docker runtime](https://github.com/fernandoconislla/llm-game-store/actions/runs/47706159825). The Docker run separately confirmed real Mistral/RAG chat and persisted history, then tested both outcomes of the deterministic refund workflow over HTTP. No permanent deployment or real payment is part of this revision.

## Private order summaries in LevelUp

LevelUp can summarize the authenticated customer's latest or specific order without moving billing details, contact details, or activation keys into chat. Account shows the owner's profile with a private, uncached response. Orders keeps keys behind the existing reveal flow. See [LLM02 and the draft LLM03](OWASP_LLM_2026.md). LLM03 is not implemented.

Local evidence: 70 Python tests passed, including a synthetic billing-address marker checked in both Ollama requests and persisted chat, live HTTP store/refund smoke tests, the production React build, and Chromium navigation from standalone chat to Account and Orders in the same session. The model-transport regression test uses simulated inference; Docker CI independently verifies ordinary Mistral chat and the direct summary.

GitHub Actions verification of [`63bcbab`](https://github.com/fernandoconislla/llm-game-store/commit/63bcbabb8dbc2d80bd133ea45ff717a60cfacb3c): [70 backend and model-transport checks passed](https://github.com/fernandoconislla/llm-game-store/actions/runs/47707806009), and [the Docker integration passed](https://github.com/fernandoconislla/llm-game-store/actions/runs/47707806102). The Docker job checked the authenticated direct order summary without the demo address or key, Mistral/RAG conversation and history separately, and both demo refund outcomes. The optional model-native tool path is covered with a controlled Ollama transport in contract tests, not certified by an experimental live-tool run. No permanent deployment was provisioned.

## Estado del laboratorio OWASP

- La tienda ofrece **OWASP Lab** en el pie de página; la ruta es `/owasp-lab/`.
  Los diez ejercicios se ejecutan con datos aislados en el navegador. Los
  desenlaces defectuosos son recreaciones inertes, no vías de ataque de la tienda.
- LLM01 y LLM02 conservan sus flujos defensivos reales. LLM06 y LLM09 tienen
  controles concretos adicionales en el orquestador: admisión de inferencia por
  cuenta y plazos acotados; lista revisada de fuentes públicas y validación de
  resultados recuperados. Estos controles no son límites distribuidos ni un
  detector de secretos dentro de documentos aprobados.
- Para ejecutar las comprobaciones del laboratorio: `node --test tests/owasp-lab/scenarios.test.mjs`.
  [Definiciones y alcance escenario por escenario](OWASP_LLM_2026.md#estado-actual-de-la-aplicación-y-del-laboratorio).

**Validación local:** compilación TypeScript/Vite; 74 pruebas Python y 13 pruebas
Node aprobadas; los diez ejercicios comprobados en Chromium (390 px y 1280 px)
contra FastAPI, sin errores del navegador ni llamadas externas o al API desde
el laboratorio. Las comprobaciones HTTP del catálogo y las cuentas demo,
la consulta directa de LevelUp y el flujo de devolución también pasaron. Esta
verificación local no ejecutó inferencia con Ollama.

## Brand update — 2026-12-07

Neural Azure approved; replaces the original green identity. Existing SVG paths and layout, game covers, commercial logic, LevelUp behavior and OWASP exercise logic are unchanged. Storefront and isolated lab styles updated; browser validation pending.

Follow-up palette audit: legacy controller and placeholder SVGs aligned, shared CSS tokens introduced, and static regression tests added. Browser and CI verification must be recorded separately; no functional or backend changes.

## Deployment profiles
ONLY-APP and FULL are configured in Compose. ONLY-APP starts only the integrated API; FULL starts Ollama and provisions the configured missing model automatically. Existing external Ollama settings are retained. CI now checks ONLY-APP without inference, FULL auto-provisioning and restart persistence before real inference tests. Runtime evidence for this revision is pending.
