# LLM Game Store

An educational LLM security laboratory built around the fictional LLM Game Store video game shop, targeting the OWASP Top 10 for LLM Applications 2026.

**Development status:** initial commercial backend only. The chatbot, RAG, tools and intentional LLM vulnerabilities have not been implemented. Do not expose the eventual lab to the Internet. Use synthetic data only.


## Mandatory security boundary

- The ordinary web store, commercial API, authentication, authorization, checkout, inventory, order and license services, and commercial database must be designed and tested securely. No intentional Web/API/Mobile vulnerabilities may be introduced in these paths.
- Intentional weaknesses belong exclusively to the AI assistant and its dedicated orchestration, prompts, retrieval, embeddings/vector store, model integrations, tool adapters, or AI output handling, as required by an approved OWASP LLM scenario.
- If a scenario affects commercial data or actions, its root cause must be in the assistant layer. Do not weaken ordinary commercial endpoints to make an AI scenario exploitable. Isolate synthetic lab data and any scenario-specific permissions or adapters; never expose administrative secrets to the assistant.
- Add regression tests for ordinary store authorization, input validation, price and inventory integrity, and customer data isolation whenever an AI scenario is introduced. Fix incidental non-LLM defects. This is a security design requirement, not a guarantee that the implementation is vulnerability-free.

The commercial backend was adapted from the separate [SIMA Store](https://github.com/fernandoconislla/sima-store) Android lab; LLM Game Store is an independent application with its own identity.

## AI assistant

The AI assistant name is pending approval. GameMate is the current proposal. The chat interface and AI integration are not implemented yet.

## Start locally

Requires Docker and Docker Compose.

```bash
git clone https://github.com/fernandoconislla/llm-game-store.git
cd llm-game-store
docker compose up --build
```

- Swagger: http://127.0.0.1:8100/api/docs
- Catalog: http://127.0.0.1:8100/api/games
- Use `sudo` before Docker commands on Kali if needed.
- If port 8100 is in use, set `STORE_PORT=8110` in a local `.env` file (see `.env.example`).

## Demo accounts

| Account | Email | Demo password |
|---|---|---|
| Alice | alice@llm-game-store.test | LLMGameStoreDemo! |
| Bob | bob@llm-game-store.test | LLMGameStoreDemo! |

Existing LLM Game Store databases from before the rename migrate the two seeded demo email addresses and the old default demo password automatically on startup. Existing orders and issued licenses are preserved; sign in again after migration.

The catalog includes 20 titles and fictional platform offers. All prices, purchases and licenses are simulated. No real payments or activation services are used. Covers currently use a temporary placeholder.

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
docker compose exec api python -c "import os; from backend.db import reset_lab_data; reset_lab_data(os.environ['SQLITE_PATH'])"
```

The administrative HTTP reset route is disabled by default; it can be enabled locally with a random `LAB_RESET_SECRET` (at least 32 characters), passed in `X-Lab-Reset-Code`. It is not available to the future chatbot or ordinary customers. Do not put the secret in client code. A randomly generated JWT key is used unless a local `JWT_SECRET` is configured; default sessions expire on process restart.

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Project decisions: [context/README.md](context/README.md).
