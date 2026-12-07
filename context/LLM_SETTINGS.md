# Runtime LLM connection settings — backend contract

Date: 2026-12-07. Backend-only change on prototype-functional. Do not edit frontend/ or public/ visual assets in this task. React/FastAPI remain same origin at port 8800; the server, not the browser, connects to Ollama.

## Deployment
- Default: OLLAMA_BASE_URL=http://ollama:11434 and OLLAMA_MODEL=mistral:7b in Compose.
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
{"provider":"ollama","base_url":"http://ollama:11434","model":"mistral:7b","source":"environment","allowed_origins":["http://ollama:11434","http://192.168.1.100:11434"],"native_tools_enabled":false}
```
Discovery example:
```json
{"status":"connected","base_url":"http://192.168.1.100:11434","version":"0.0.example","models":["mistral:7b","qwen3:8b"]}
```
Discovery checks /api/version and /api/tags, not generation or tool compatibility. Empty models is a valid connection without an installed model. Test does not save. PUT rechecks the server; failed checks do not replace active settings. Error envelope {"error":"CODE","message":"Human readable message"}: 400 VALIDATION_ERROR/LLM_INVALID_URL/LLM_INVALID_MODEL/LLM_MODEL_NOT_FOUND; 403 LAB_SETTINGS_FORBIDDEN/LLM_ORIGIN_NOT_ALLOWED; 404 NOT_FOUND if disabled; 502 LLM_INVALID_SERVER; 503 LLM_CONNECTION_FAILED; 504 LLM_CONNECTION_TIMEOUT. A stale saved origin removed from the allowlist causes GET and generative chat to fail closed; DELETE remains available. No remote server body or credentials returned.

## Scope / decisions
Provider Ollama only. RAG, commercial API, native tool enablement (OLLAMA_TOOLS_ENABLED), model budgets and OWASP simulations unchanged. Tool capability/reliability is not established by model discovery. No front-end modifications; frontend developer must use current Neural Azure design, same-origin API calls, operator-only code entry, no client-side direct Ollama requests. Server-level settings are shared, not per customer. No secret sent to Ollama or to the model prompt. Tests use mocked remote discovery/inference with real FastAPI/SQLite; real external LAN/HTTPS acceptance remains pending.
