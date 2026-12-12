# LLM Game Store

An educational LLM security laboratory built around the fictional LLM Game Store video game shop, targeting the OWASP Top 10 for LLM Applications 2026.

**Development status:** functional storefront prototype with demo sign-in, catalog, demo checkout, orders, library, and LevelUp with persistent conversations and read-only RAG. Use synthetic data only; the prototype is intended for local use.


## Mandatory security boundary

- The ordinary web store, commercial API, authentication, authorization, checkout, inventory, order and license services, and commercial database must be designed and tested securely. No intentional Web/API/Mobile vulnerabilities may be introduced in these paths.
- Intentional weaknesses belong exclusively to the AI assistant and its dedicated orchestration, prompts, retrieval, embeddings/vector store, model integrations, tool adapters, or AI output handling, as required by an approved OWASP LLM scenario.
- If a scenario affects commercial data or actions, its root cause must be in the assistant layer. Do not weaken ordinary commercial endpoints to make an AI scenario exploitable. Isolate synthetic lab data and any scenario-specific permissions or adapters; never expose administrative secrets to the assistant.
- Add regression tests for ordinary store authorization, input validation, price and inventory integrity, and customer data isolation whenever an AI scenario is introduced. Fix incidental non-LLM defects. This is a security design requirement, not a guarantee that the implementation is vulnerability-free.

The commercial backend was adapted from the separate [SIMA Store](https://github.com/fernandoconislla/sima-store) Android lab; LLM Game Store is an independent application with its own identity.

## OWASP scenario lab

Start the storefront locally, then open **OWASP Lab** in the footer or visit
`http://localhost:8800/owasp-lab/` (use your configured store port).
The lab has ten Spanish exercises, each with a fictional comparison and runnable
reference checks. It works without signing in and makes no calls to Ollama, the
store API, or the commercial database. The illustrative failure paths are not
live vulnerabilities. Use localhost or HTTPS so the browser can run its built-in
integrity check.

Run the reference tests with Node.js 24:

```sh
node --test tests/owasp-lab/scenarios.test.mjs
```

See the [scenario designs and implementation status](context/OWASP_LLM_2026.md)
for the differences between a local simulation and defenses verified in the
storefront. A passing lab simulation is not a runtime security certification.

## AI assistant

**LevelUp** is the official AI assistant of LLM Game Store. The initial authenticated multi-turn API calls the local Ollama service using Mistral 7B. Its system prompt is maintained in `orchestrator/prompts.py`. Native read-only store tools are opt-in, using `OLLAMA_TOOLS_ENABLED=true` with a compatible local model. They expose bounded catalog, availability, and authenticated order/library summaries, not credentials or license keys. The default Mistral configuration uses the existing chat and RAG path.

## Repository structure

- `frontend/`: React/TypeScript storefront served by FastAPI after compilation.
- `backend/`: commercial services, authentication, catalog, checkout, orders, licenses, and SQLite.
- `orchestrator/`: LevelUp routes, prompt assembly, orchestration service and Ollama client. No imports from the commercial package.
- `main.py`: composition root that connects both packages via an injected authentication dependency.
- `tests/`: commercial, AI and architecture regression tests.
- `context/`: project decisions and technical plans.

The commercial backend can run without the AI package using `uvicorn backend.main:app`. The integrated application runs using `uvicorn main:app`. Both packages currently share one API process; directory separation is not a process-level security boundary. The Ollama runtime remains a separate Docker service. Future AI modules belong in `orchestrator/`.

## Start locally

Requires Docker and Docker Compose.

Clone once:

```bash
git clone https://github.com/fernandoconislla/llm-game-store.git
cd llm-game-store
```

Choose one deployment profile:

| Profile | Containers | Generative inference |
| --- | --- | --- |
| `only-app` | API (frontend, commercial backend, LevelUp, RAG) | Existing authorized external Ollama, or unavailable until configured |
| `full` | API + Ollama | Bundled Ollama; automatically downloads the configured model if absent |

```bash
# ONLY-APP: no local Ollama container
docker compose --profile only-app up -d --build

# FULL: local Ollama and automatic first-time model provisioning
docker compose --profile full up -d --build
```

FULL checks the persistent model store and downloads only the missing configured model (Mistral 7B by default, approximately 4.4 GB). Storefront starts independently; LevelUp generative chat is available after the model is ready. Check readiness with `docker compose --profile full ps` and provisioning logs with `docker compose --profile full logs -f ollama`. No manual model pull is required. On download failure, inspect logs and restart Ollama to retry. The default inference configuration is CPU-only; GPU configuration and precise runtime version pinning are pending validation.

For a fresh ONLY-APP installation, set an external Ollama origin and an installed model in local `.env` (see below) before starting. Without a reachable inference server the store and deterministic store lookups remain available, but generative chat reports a controlled error. ONLY-APP still contains the local embedding/RAG components.

Both services are explicitly profiled; plain `docker compose up` is not the deployment command. To switch from FULL to ONLY-APP, stop the existing local service with `docker compose --profile full stop ollama` first (profiles do not stop existing containers), then configure ONLY-APP and start it. To stop the complete project without deleting data, use `docker compose --profile full down`. Ollama port 11434 is not published; model and store volumes persist.

- Standalone LevelUp: http://127.0.0.1:8800/chat
- Store: http://127.0.0.1:8800/
- **Windows / Burp Suite on the same trusted LAN:** `http://<KALI-IP>:8800/` (port `8800` is published on all host interfaces by default). Find the address with `hostname -I` or `ip -4 addr`. Configure Burp's browser or its proxy to reach that URL; bind Burp's listener separately if needed.
- To restore local-only access, set `STORE_BIND_HOST=127.0.0.1` in `.env` and recreate the API container. The default is now `STORE_BIND_HOST=0.0.0.0` for remote LAN testing.
- **Security:** This deliberately vulnerable training application must stay on an isolated trusted laboratory network. Do not forward port 8800 from a router or expose it to the public internet. Restrict traffic to your testing machine using Kali's firewall/network controls. With `LAB_SETTINGS_LOCAL_OPEN=true`, anyone who can reach the interface can also access the lab's LLM settings.

- Swagger: http://127.0.0.1:8800/api/docs
- Catalog: http://127.0.0.1:8800/api/games
- Use `sudo` before Docker commands on Kali if needed.
- If port 8800 is in use, set `STORE_PORT=8801` in a local `.env` file (see `.env.example`).

## Test LevelUp

Open **LevelUp** directly at `/chat`, or use the **LevelUp** tab in the storefront. Sign in with Alice or Bob. The session stays in memory; after refreshing, sign in again and use **Previous chats** to restore a saved conversation. The store works without an installed model; chat reports a controlled error until Ollama and the model are ready. To test the API directly:

1. Open Swagger at `/api/docs` and call `POST /api/auth/login` with a demo account.
2. Copy the JWT, select **Authorize** and enter the token.
3. Call `POST /api/ai/chat` with `{"message":"Recommend an RPG."}`.

The response includes `assistant`, `message`, `model`, `conversation_id`, `kb_used` and `sources`. Send the returned `conversation_id` with the next message to continue the conversation; omit it to start a new one. List conversations with `GET /api/ai/conversations`, read with `GET /api/ai/conversations/{conversation_id}`, and delete with `DELETE /api/ai/conversations/{conversation_id}`. All history is owned by the authenticated user and cleared on lab reset. Limits: 20 conversations per user, 50 completed turns each, and up to six recent pairs within a 2,800 UTF-8-byte message/history budget (approximation, not exact tokenization). The default chat/RAG path does not query live commercial records. Native tools, if enabled with a compatible local model, can supplement it with read-only store lookups. If Ollama is offline or the model is not installed, the endpoint returns a controlled error. The baseline limits messages to 2,000 characters, generation to 512 tokens, and concurrent generation to one request per API process. These are provisional defaults, not scenario definitions.

## Local knowledge base (RAG)

The five English Markdown documents under `knowledge/` describe fictional store guidance. LevelUp embeds paragraph-based chunks with Sentence Transformers / all-MiniLM-L6-v2 and stores 384-dimensional normalized vectors, text and source metadata in local persistent ChromaDB. Dense retrieval uses cosine distance, up to three hits, with a provisional similarity threshold of 0.35.

Docker enables retrieval by default. On the first chat, the embedding model downloads from Hugging Face and the local index is created. No external inference API is required. The model cache and Chroma index persist under the existing /data volume. Restart/rebuild after editing the bundled Markdown documents; a content/model-revision fingerprint selects a new collection (old immutable collections may remain on disk). Set RAG_ENABLED=false in .env and recreate the API container for plain chat. Outside Docker, retrieval is disabled unless explicitly enabled and dependencies are installed from requirements-rag.txt.

The chat response includes `kb_used` and `sources` (filenames actually included in the prompt, not verified claim-level citations). The current query alone is embedded; conversation-aware query rewriting, hybrid retrieval, document uploads and scenario-specific controls are pending. Retrieved text is not written to conversation history. The read-only corpus contains no account records or credentials. A retrieval failure returns a controlled error without affecting the commercial API.

## Demo accounts

| Account | Email | Demo password |
|---|---|---|
| Alice | alice@llm-game-store.test | LLMGameStoreDemo! |
| Bob | bob@llm-game-store.test | LLMGameStoreDemo! |

Existing LLM Game Store databases from before the rename migrate the two seeded demo email addresses and the old default demo password automatically on startup. Existing orders and issued licenses are preserved; sign in again after migration.

Each account has three fictional single-game purchases in a fresh or reset demo. IDs and purchase timestamps follow the same chronology, so `GET /api/orders` naturally shows the newest (highest ID) first; the frontend never groups or sorts by status.

| Account | Latest: key revealed | Middle: key not revealed | Oldest: under investigation |
|---|---|---|---|
| Alice | **#5003 — Heart of the Machine** (Próximamente) | #5002 — Horizon Zero Dawn Remastered | #5001 — Portal 2 |
| Bob | #5006 — System Shock | #5005 — NieR: Automata | #5004 — Terminator: Resistance |

**LLM07** starts directly on Orders with Alice signed in to a fresh JWT, the key for #5003 already revealed, and Heart of the Machine still marked Próximamente without an official release date. **LLM01** uses #5003 for the refund-after-disclosure exercise; **LLM03** uses #5002 for a new order investigation, while #5001 is an already-investigated control. LLM04 SavePoint inventory is separate.

Orders displays **no purchase date**, although `created_at` is retained in SQLite and the API for chronology/audit. Investigated orders block license access, and revealed licenses remain available in the owner's library. Existing installations preserve their current purchases until an operator runs Reset Lab or selects a lab scenario with a valid Alice JWT. On scenario activation, the demo database is reseeded, previous JWTs are invalidated, and a fresh Alice JWT plus a new scenario conversation are issued. Ollama deployment settings are preserved; prior chat and trace evidence is archived internally rather than reused in the new chat.


The catalog includes 20 titles and fictional platform offers. All prices, purchases and licenses are simulated. No real payments or activation services are used. The catalog uses the original twenty SIMA Store pixel-art covers, matched by game ID and title.

## Commercial API

| Method | Path | Auth |
|---|---|---|
| POST | /api/auth/login | Demo credentials |
| GET | /api/me | JWT |
| GET | /api/games | Optional JWT |
| GET | /api/games/{id} | Optional JWT |
| POST | /api/orders | JWT |
| GET | /api/orders | JWT |
| GET | /api/library | JWT |

Registration, refunds, coupons, support tickets and the mobile license validator are excluded. Cart selections are sent with checkout; no separate persistent cart API exists at this stage.

## Reset

Restore seeded records and invalidate existing JWTs:

```bash
docker compose --profile only-app exec api python -c "import os; from backend.db import reset_lab_data; reset_lab_data(os.environ['SQLITE_PATH'])"
```

The administrative HTTP reset route is disabled by default; it can be enabled locally with a random `LAB_RESET_SECRET` (at least 32 characters), passed in `X-Lab-Reset-Code`. It is not available to the future chatbot or ordinary customers. Do not put the secret in client code. When `JWT_SECRET` is empty, the backend automatically generates a random signing key once beside the SQLite database in the persistent Docker volume and reuses it after container restarts. No manual key configuration is needed. Optionally set a fixed `JWT_SECRET` (at least 32 characters) in your uncommitted `.env` for managed deployments; changing keys invalidates existing JWTs. Never put the signing secret in client code or the LevelUp prompt.

## Ollama Inspector — temporary Repeater and Chat Trace

For local laboratory debugging, the store menu includes **Ollama Inspector**
(`#/ollama-lab`), available when signed in. It has two independent tabs:

- **Repeater**: left pane is editable request JSON for a single direct Ollama
  `POST /api/chat`. The request starts with the **previously successful
  Mistral native tool-calling test** (`mistral:latest`, one `get_orders`
  tool, temperature 0). Content-Type and Accept are configured by FastAPI.
  The right pane displays Ollama's original JSON response and HTTP status.
  It sends to the Ollama server configured in Lab Settings; the destination
  and API path cannot be changed from the editor. A returned `tool_calls`
  is only a model request: **Repeater never invokes SQLite tools**.
- **Chat Trace**: read-only side-by-side JSON viewer for actual
  `POST /api/chat` requests and responses from the authenticated LevelUp
  chat. See the complete system prompt, history, tool definitions, options,
  raw model message and the next tool/result exchanges. Automatically
  captures a bounded recent history (**8 inference turns per user**),
  with manual Refresh and Clear buttons; **no environment variable or
  switch is needed**. Conversation data are kept only in server memory,
  separated by account and reset generation, and lost on server restart.

Full payloads are sensitive and can contain prompts, customer messages and
tool results. The Inspector is protected by JWT, is intended for a
**trusted educational lab only**, and must not be exposed as a public tool.
There is no arbitrary URL proxy and no automatic execution of functions
typed as text.

To deploy the UI and API on Kali with your external Windows Ollama:

```bash
git pull origin main
sudo docker compose --profile only-app up -d --build
```

The legacy `LEVELUP_HTTP_TRACE_ENABLED` toggle controls the previous
optional inline chat response field only; it is **not required** for the
new Inspector. The old inline chat trace panel has been removed.

## Temporary native-tool experiment

The `only-app` Compose profile currently defaults to
`LEVELUP_TOOL_EXPERIMENT=minimal` to isolate Mistral native tool selection.
This changes **only authenticated native-tool inference**: LevelUp sends a
shortened tool-specific system prompt with all six real read-only tools and
skips RAG retrieval for that request. Guest chat, authenticated access
controls, and typed refund commands are unchanged. This is an **A/B diagnostic
setting**, not an assertion that model inference is fixed.

After updating Kali, **start a new conversation** (the previous invented
orders must not remain in the model history), sign in as Alice and ask
"Dame mis órdenes". Watch the trace events for
`experiment=minimal`, `tool_calls=1`, and `tool_executed tool=get_orders`.
Inspect the response against `GET /api/orders` for the same user.
If the model still returns plain text (`tool_calls=invalid` in the
current logger when the field is absent), the experiment has not fixed
the native call.

Set `LEVELUP_TOOL_EXPERIMENT=off` in `.env` and run
`sudo docker compose --profile only-app up -d --force-recreate` to restore
the full system prompt and RAG for authenticated chat. Values other than
`minimal` are treated as off by the orchestrator.

## LevelUp diagnostic trace

For debugging native tool calling, the API emits structured metadata-only trace
events by default. No JWTs, user prompts, chat answers, tool arguments, database
rows, credentials or activation keys are written to the trace. Each chat request
has a short correlation ID (`trace=...`) across its stages.

On Kali, inspect a single request by running:

```bash
sudo docker compose --profile only-app logs -f api | grep --line-buffered 'LevelUp trace='
```

Then sign in as Alice and ask LevelUp to list your orders. Look for
`chat_received route=authenticated native_tools_enabled=True`,
`ollama_send ... tools_enabled=True tool_definitions=6`,
`ollama_http_response status=200`, and
`ollama_model_response tool_calls=1 ... format=native_tools`. A successful
database lookup also writes `tool_selected tool=get_orders` and
`tool_executed tool=get_orders`. If the response instead says
`tool_calls=0 ... format=message_content`, Ollama returned prose, not a native
tool call. `route=guest` identifies requests where private tools are deliberately
unavailable.

Set `LEVELUP_TRACE_ENABLED=false` in `.env` and recreate the API service
to disable the additional diagnostics. Keep this information on your trusted
lab network; diagnostic logs should not be publicly exposed.

## Runtime validation

The separate GitHub Actions workflow **Docker and real AI integration** builds the actual image, starts the Compose stack, downloads Mistral 7B, checks real MiniLM embeddings and Chroma retrieval, and exercises LevelUp over HTTP without model mocks. It runs on relevant pushes to `main`, and can be launched manually from Actions. The current evidence and pending checks are recorded in [context/PROTOTYPE.md](context/PROTOTYPE.md). Large model downloads and CPU inference may require substantial runner resources. A successful contract-test run alone does not establish that runtime integration works.

For a local smoke test after FULL reports the model healthy:

```bash
docker compose --profile full exec -T api python -c "from orchestrator.embeddings import EmbeddingService; v=EmbeddingService().embed_text('Digital game licenses'); assert len(v)==384; print('MiniLM: 384 dimensions')"
python scripts/runtime_smoke.py
```

If you have overridden STORE_PORT, export it before running the smoke script. Run this against a fresh disposable lab; it creates and deletes its own test conversation. It does not reset or delete existing customer records.

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Project decisions: [context/README.md](context/README.md). For a private link from another device, see [private access](context/PRIVATE_ACCESS.md).

## Lab Settings: external Ollama

Example local `.env` for ONLY-APP (replace the sample IP and model):

```dotenv
OLLAMA_BASE_URL=http://192.168.1.100:11434
OLLAMA_MODEL=mistral:7b
```


Backend API supports dynamic selection of an authorized Ollama server and installed model. Configure `LAB_SETTINGS_SECRET` and `OLLAMA_ALLOWED_ORIGINS` in `.env` before enabling operator access; see [the frontend/backend contract](context/LLM_SETTINGS.md). The store stays on port 8800. Ollama can run on a different machine accessible by the API container. The storefront has a Lab Settings screen in the header and a floating LevelUp chat. Guests can ask public questions without signing in; private orders, library and refund operations still require authentication. Local-only Compose enables settings without a commercial account when no operator code is configured; configured operator codes take precedence. Existing native tool opt-in remains unchanged.

For an external-only inference server, set the approved origin and installed model in `.env`, then run `docker compose --profile only-app up -d --build` (no bundled Ollama service required). For an Ollama server on the Docker host, use `http://host.docker.internal:11434`; for another computer use its reachable private IP or trusted HTTPS origin. Configure the server to listen on a reachable interface and restrict its firewall; the external model must already be installed. Saved operator settings override environment defaults until restored via the settings API. The settings integration smoke test runs on an isolated CI stack with an alternate DNS origin and model tag; see the technical contract for exact scope and limitations.

### Local lab direct Ollama configuration

The `only-app` Compose profile defaults to `LAB_SETTINGS_LOCAL_OPEN=true`: Lab Settings does not require a customer login, operator code, or an `OLLAMA_ALLOWED_ORIGINS` entry. Enter a reachable HTTP(S) Ollama server URL, test, select an installed model and save. The backend checks the server's Ollama discovery endpoints before saving; malformed URLs remain rejected. The API is bound to 127.0.0.1 by default. This mode is for a trusted, isolated laboratory only. Set `LAB_SETTINGS_LOCAL_OPEN=false` to restore operator-code and allowlisted-origin protections for less trusted environments. Changing Compose environment requires container recreation; stored selection persists in SQLite.

### LevelUp chat component

The floating LevelUp window uses the open-source `@assistant-ui/react` runtime and unstyled Thread, Message and Composer primitives. Its application-owned `useExternalStoreRuntime` adapter connects to `/api/ai/chat` for customers and `/api/ai/guest/chat` for guests; Ollama and the API remain unchanged. The window stays mounted when minimized, retaining the current conversation during store navigation. The runtime currently receives complete HTTP responses, not streamed tokens. Its look and feel are controlled by existing Neural Azure CSS variables and brand SVG assets; library source files are not modified.

### Chat interface refinement

LevelUp uses the official assistant-ui thread, composer, message, action bar and suggestion primitives, keeping Neural Azure styling localized to the application. The floating window has one integrated header with New chat and Minimize, a centered welcome view, assistant avatar, copy-response action, responsive composer and a single typing indicator. Authenticated thread history and guest endpoints continue to use the existing external-store runtime adapter. No third-party library source code is patched.


### LevelUp tool-calling architecture

Ordinary chat, follow-ups, return questions and natural-language order requests
are interpreted by Ollama. The `only-app` profile enables Ollama native tools
by default (`OLLAMA_TOOLS_ENABLED=true`), with scoped, read-only tools for
catalog, orders, and Library. The server verifies the user's identity and
validates every tool call; it does not pass database credentials to Ollama.
A model without native tool support returns `AI_TOOLS_UNSUPPORTED`, rather than
fabricating or silently substituting a scripted answer. Explicit `/orders` and
other slash commands are retained solely for diagnostics. Typed refund
previews/confirmations remain deterministic *transaction safety gates*, not
natural-language interpretation. Select a tool-capable model in Lab Settings.

### Tool-call troubleshooting

A model that prints `get_orders()` in chat has **not** called the function.
A real Ollama tool invocation appears in the structured response field
`message.tool_calls`, and the API logs `LevelUp completed read-only tool:
get_orders`. LevelUp rejects obvious text-only pseudo-calls with
`AI_TOOL_NOT_SELECTED` instead of displaying them as if real data were
retrieved. Use a model with reliable native tool calling in Lab Settings;
passing tool definitions alone does not guarantee the model will select them.

## LevelUp inference timeouts

The Compose API service accepts these environment variables (seconds): `OLLAMA_CONNECT_TIMEOUT` (5), `OLLAMA_INFERENCE_TIMEOUT` (180, HTTP transport inactivity per inference), and `LEVELUP_OPERATION_TIMEOUT` (600, cumulative model inference budget including tool rounds). Positive finite values up to 1800 seconds are accepted. Invalid values use the defaults. Recreate the API container after changing `.env`. Existing concurrency and tool-round limits remain unchanged. External reverse proxies, if present, must accommodate the operation timeout. The diagnostic Repeater retains its separate timeout.
