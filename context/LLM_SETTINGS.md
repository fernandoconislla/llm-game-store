# Runtime LLM connection settings — backend contract

Date: 2026-12-07. Backend-only change, consolidated on main. Do not edit frontend/ or public/ visual assets in this task. React/FastAPI remain same origin at port 8800; the server, not the browser, connects to Ollama.

## Deployment
- FULL: docker compose --profile full up -d --build; internal Ollama auto-provisions OLLAMA_MODEL if absent. ONLY-APP: docker compose --profile only-app up -d --build; API only, with a reachable external OLLAMA_BASE_URL for generation. Default URL remains http://ollama:11434; without local or external inference the store remains usable. Host-installed Ollama can be reached using http://host.docker.internal:11434 if listening on an accessible interface.
- Set a distinct LAB_SETTINGS_SECRET (random, >=32 characters) in local .env to enable the operator settings endpoints. Do not commit the secret. Empty disables them; customer JWTs do not authorize changes.
- Set OLLAMA_ALLOWED_ORIGINS to comma-separated exact trusted origins, e.g. http://192.168.1.100:11434,https://ollama.lab.example. The configured default origin is automatically included. Recreate the API container only when changing the operator allowlist or initial environment defaults. Switching among allowed servers and models needs no restart. DNS entries must be operator-controlled; use literal addresses for LAN hosts or trusted HTTPS names. Do not allow arbitrary public or untrusted destinations. Use network ACLs/firewall to limit Ollama access.
- HTTP or HTTPS with normal TLS certificate verification, no proxy environment, no redirects, no URL credentials, custom path, query or fragment. No proxy/API-key authentication support yet. The Ollama server must expose its native API to the API container, and must already have a model installed. The app will not pull models remotely.
- Settings persist in singleton SQLite llm_settings. Save verifies connectivity and model membership before atomic replacement. Existing chats pick up the selected connection on the next generative turn; all inference calls for one turn share a snapshot. Direct commands/refunds remain independent of Ollama. Reset lab data preserves deployment settings; DELETE settings restores environment defaults. Removing an origin blocks any stored override pointing to it until restored/reset.

## API contract (relative same-origin URLs)
All four endpoints require X-Lab-Settings-Code (operator-supplied; never hardcode, log or persist in browser storage). Responses use Cache-Control: no-store. No customer JWT required for this independent operator authorization.

| Method | Path | Request | Success |
|---|---|---|---|
| GET | /api/lab/llm/settings | none | Settings |
| POST | /api/lab/llm/test | {"base_url":"http://192.168.1.100:11434"} | Discovery |
| PUT | /api/lab/llm/settings | {"base_url":"http://192.168.1.100:11434","model":"qwen3:8b"} | Settings |
| DELETE | /api/lab/llm/settings | none | Settings restored to environment |

Settings example:
```json
{"provider":"ollama","base_url":"http://ollama:11434","model":"qwen3.5:9b","source":"environment","allowed_origins":["http://ollama:11434","http://192.168.1.100:11434"],"native_tools_enabled":false}
```
Discovery example:
```json
{"status":"connected","base_url":"http://192.168.1.100:11434","version":"0.0.example","models":["mistral:7b","qwen3:8b"]}
```
Discovery checks /api/version and /api/tags, not generation or tool compatibility. Empty models is a valid connection without an installed model. Test does not save. PUT rechecks the server; failed checks do not replace active settings. Error envelope {"error":"CODE","message":"Human readable message"}: 400 VALIDATION_ERROR/LLM_INVALID_URL/LLM_INVALID_MODEL/LLM_MODEL_NOT_FOUND; 403 LAB_SETTINGS_FORBIDDEN/LLM_ORIGIN_NOT_ALLOWED; 404 NOT_FOUND if disabled; 502 LLM_INVALID_SERVER; 503 LLM_CONNECTION_FAILED; 504 LLM_CONNECTION_TIMEOUT. A stale saved origin removed from the allowlist causes GET and generative chat to fail closed; DELETE remains available. No remote server body or credentials returned.

## Scope / decisions
Provider Ollama only. RAG, commercial API, native tool enablement (OLLAMA_TOOLS_ENABLED), model budgets and OWASP simulations unchanged. Tool capability/reliability is not established by model discovery. No front-end modifications; frontend developer must use current Neural Azure design, same-origin API calls, operator-only code entry, no client-side direct Ollama requests. Server-level settings are shared, not per customer. No secret sent to Ollama or to the model prompt. Tests use mocked remote discovery/inference with real FastAPI/SQLite; real external LAN/HTTPS acceptance remains pending.

## Runtime acceptance and external deployment

The initial backend contract CI passed on run [47904583803](https://github.com/fernandoconislla/llm-game-store/actions/runs/47904583803). Its original runtime run was cancelled; a passing run on an earlier unrelated commit is not evidence for this implementation.

The revised Docker workflow generates an ephemeral operator code and adds a CI-only second DNS origin using tests/compose.llm-settings.yaml. It copies the installed Mistral tag under a second name (same weights), checks actual /api/version and /api/tags, refuses unapproved origins and missing models, switches during a persisted conversation, restarts only the API, verifies the saved choice with actual inference and restores defaults. This checks a real local inference server, not distinct model weights, separate physical hosts or HTTPS certificates. The new run must pass before claiming runtime validation. Native tool selection remains separately opt-in.

For an external-only deployment (no bundled Ollama process): set OLLAMA_BASE_URL to the authorized server's origin, OLLAMA_MODEL to an installed model, LAB_SETTINGS_SECRET to a random local secret, and OLLAMA_ALLOWED_ORIGINS to additional approved origins. Run docker compose --profile only-app up -d --build. The inference server must listen on its private reachable interface; an operator should restrict the firewall to the Docker host/network. For HTTPS use a certificate trusted by the API container. If using a reverse proxy with authentication, its integration is not yet supported; do not expose an unauthenticated Ollama service to the public Internet. Test the actual LAN from the settings API, then make a real LevelUp request. The internal default ollama hostname only resolves inside the Compose network; localhost in the API container is not the Windows host.
