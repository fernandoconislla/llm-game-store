# Commercial backend plan

Date: 2026-12-05
Status: preliminary static review, not implementation or runtime validation.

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

## Proposed minimal business extensions
1. Order detail and order status, with ownership checks.
2. Refund requests, with status, eligibility policy and synthetic audit history.
3. License activation status if needed by the refund policy.
4. Catalog search and availability interfaces suitable for assistant tools.
5. Coupons and support tickets remain optional until scenario requirements justify them.

## Implementation sequence
1. Complete source audit, including license validator and tests.
2. Port and harden the commercial baseline in llm-game-store.
3. Add required business extensions and tests for authentication, authorization, inventory, orders, refunds and reset.
4. Create Ollama/Mistral chat integration, then system prompt and conversation history.
5. Add Sentence Transformers/all-MiniLM-L6-v2, ChromaDB and RAG.
6. Implement constrained commercial tool interfaces and web frontend.
7. Verify OWASP 2026 taxonomy and design/validate distinct lab scenarios on the LLM surface; establish the scenario matrix before finalizing tool and document contracts.
8. Validate deployment, reset, walkthroughs and reproducibility.

No application code has been copied or changed at this stage. Proposed business additions are subject to user approval and scenario design.
