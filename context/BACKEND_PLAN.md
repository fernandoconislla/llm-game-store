# Commercial backend plan

Date: 2026-12-05
Status: commercial backend implemented; baseline automated tests passed on GitHub Actions run 47579766521 (commit 6f9039815160690175679eaf321b7328d4f69518). Docker deployment remains unverified. Initial AI integration is tracked separately in AI_PLAN.md.

## Source
Original project: https://github.com/fernandoconislla/sima-store (main). Read-only review of README, repository tree, backend/main.py, backend/security.py, backend/models.py, backend/db.py, compose.yaml and requirements.txt. Original repository unchanged.

## Reusable baseline
- Python/FastAPI, SQLite, Pydantic validation, scrypt password hashing, parameterized queries in inspected account/order/library handlers.
- Existing endpoints: POST /api/auth/login, GET /api/me, GET /api/games, GET /api/games/{id}, POST /api/orders, GET /api/orders, GET /api/library.
- Existing tables: users, games, game_offers, orders, order_items, lab_reset_generation.
- Catalog and platform offers, purchase and inventory logic, synthetic users and orders, brand assets.
- Existing license validator is a separate router; its suitability for the new lab requires review.

## Exclusions and hardening
- Customer self-registration is out of scope for the initial version (user decision, 2026-12-05). Exclude POST /api/auth/register and registration UI; retain login with seeded Alice and Bob accounts.
- Do not copy Android code, Mobile walkthroughs, PIN/offline storage mechanisms, or intentional mobile weaknesses.
- Replace the fixed public JWT signing secret with a locally generated/configured secret, never supplied to the LLM.
- Review reset authorization, validator access, demo profile data exposure, dependencies and all customer ownership checks before reuse.
- Keep reset operations separate from assistant tools.
- Use distinct database and Docker volumes; no shared runtime data with original SIMA Store.
- No ordinary commercial endpoint should intentionally bypass identity or authorization.


## Mandatory security boundary

- The ordinary web store, commercial API, authentication, authorization, checkout, inventory, order and license services, and commercial database must be designed and tested securely. No intentional Web/API/Mobile vulnerabilities may be introduced in these paths.
- Intentional weaknesses belong exclusively to the AI assistant and its dedicated orchestration, prompts, retrieval, embeddings/vector store, model integrations, tool adapters, or AI output handling, as required by an approved OWASP LLM scenario.
- If a scenario affects commercial data or actions, its root cause must be in the assistant layer. Do not weaken ordinary commercial endpoints to make an AI scenario exploitable. Isolate synthetic lab data and any scenario-specific permissions or adapters; never expose administrative secrets to the assistant.
- Add regression tests for ordinary store authorization, input validation, price and inventory integrity, and customer data isolation whenever an AI scenario is introduced. Fix incidental non-LLM defects. This is a security design requirement, not a guarantee that the implementation is vulnerability-free.

## Incremental business extensions
- Initial implementation is limited to the reusable commercial baseline, without customer self-registration.
- Order detail, order status, activation status, and additional search/availability interfaces are candidates, not approved additions; implement only when needed.
- Refunds, coupons and support tickets are explicitly deferred (user decision, 2026-12-05). Do not implement their endpoints, tables, tools, or UI until a concrete requirement is defined and approved.
- Prefer minimal extensions driven by actual chatbot capabilities and OWASP scenario design.

## Implementation sequence
1. Complete source audit, including license validator and tests.
2. Port and harden the commercial baseline in llm-game-store.
3. Test baseline authentication, authorization, inventory, orders, licenses and reset. Add business extensions incrementally only when requirements are defined and approved.
4. Create Ollama/Mistral chat integration, then system prompt and conversation history.
5. Add Sentence Transformers/all-MiniLM-L6-v2, ChromaDB and RAG.
6. Implement constrained commercial tool interfaces and web frontend.
7. Verify OWASP 2026 taxonomy and design/validate distinct lab scenarios on the LLM surface; establish the scenario matrix before finalizing tool and document contracts.
8. Validate deployment, reset, walkthroughs and reproducibility.

## Initial implementation
- Ported commercial routes, SQLite seed and inventory/checkout logic; retained 20 games and Alice/Bob.
- Removed registration, license validator and obsolete Android database migrations.
- Random default JWT key, optionally configured locally; HTTP reset disabled unless operator configures a secret. Demo license keys are randomized.
- Local-only Docker port 8800 (configurable), isolated volume, Swagger, CLI reset, regression tests and GitHub Actions workflow.
- Temporary shared cover placeholder until original catalog images are migrated. Brand controller SVG reused.
- Cart is a checkout payload, not a dedicated persistent API. No deferred commercial extensions or AI components added.
- Baseline automated commercial tests passed. Docker deployment and regression tests after AI integration remain to be verified.

## Independent identity (2026-12-05)
- The application and commercial brand are both LLM Game Store; SIMA Store remains only the source project reference.
- Updated Swagger, demo email domain, demo password, new license prefix, logo accessibility text, tests and documentation. Existing demo databases migrate account identities without changing IDs, orders or issued licenses; old demo sessions are invalidated. Existing license identifiers are preserved. Controller shape retained provisionally; no new visual branding has been approved.

## Package separation
The commercial package no longer imports AI modules. The root `main.py` composes the commercial application with the `orchestrator/` package through an injected router factory. Commercial-only startup remains `backend.main:app`. No ordinary commercial endpoint changes were made.
