# LLM Game Store — Project Context

Initial context snapshot: 2026-12-06. This file preserves planning decisions from that date and is **not** the authoritative current operational specification. Refer to the root README, scenario prompt files and individual walkthroughs for deployed behavior; see [maintenance audit](../docs/MAINTENANCE_AUDIT_2026-12-17.md) for cleanup status.

This directory is the persistent source of project context. Update it whenever a requirement, architectural decision, scenario, implementation milestone, or validation result changes. Distinguish approved decisions from proposals and verified results. Never store real credentials, personal data, or private conversation transcripts here.

## 1. Project identity

- Project: **LLM Game Store**
- Repository: `fernandoconislla/llm-game-store`
- Default branch: `main`
- Fictional business and application: **LLM Game Store**, a digital video game and activation license store.
- Assistant name: **LevelUp** (approved by the user). Official AI assistant of LLM Game Store. Use the exact spelling LevelUp consistently in the chat, prompts, documentation and AI integration. Authenticated web chat with multi-turn history and read-only retrieval is implemented.
- Identity decision (2026-12-05): SIMA Store is the original reference project only, not the name of this store or assistant. Use LLM Game Store consistently in the application, API, documentation and demo identities.
- Purpose: educational, intentionally vulnerable LLM application aligned with OWASP Top 10 for LLM Applications 2026.
- Reference architecture: AIGoat (https://github.com/AISecurityConsortium/AIGoat).
- Target platforms: Windows and Linux via Docker Compose.

## 2. Scope and constraints

- The intended vulnerable surface is the chat/LLM application and its integrations, not the ordinary store or commercial API.
- Use an actual generative model, not a scripted chatbot.
- Keep the original Android project `fernandoconislla/sima-store` unchanged. Reuse its commercial concepts and suitable backend components only in this new repository after review.
- Do not carry over intentional Mobile Top 10 weaknesses into the ordinary commercial backend.
- Use synthetic data and isolated local lab resources.
- Plan one distinct, realistic, reproducible scenario per OWASP category initially. Avoid unnecessary scenario overlap.
- Provide a lab reset mechanism, installation instructions, and individual walkthroughs.
- Application language: English.

- Customer self-registration is explicitly out of scope for the initial version (2026-12-05). Do not implement registration endpoints, forms, or chatbot tools for account creation. Retain login for seeded demo users.


## Mandatory security boundary

- The ordinary web store, commercial API, authentication, authorization, checkout, inventory, order and license services, and commercial database must be designed and tested securely. No intentional Web/API/Mobile vulnerabilities may be introduced in these paths.
- Intentional weaknesses belong exclusively to the AI assistant and its dedicated orchestration, prompts, retrieval, embeddings/vector store, model integrations, tool adapters, or AI output handling, as required by an approved OWASP LLM scenario.
- If a scenario affects commercial data or actions, its root cause must be in the assistant layer. Do not weaken ordinary commercial endpoints to make an AI scenario exploitable. Isolate synthetic lab data and any scenario-specific permissions or adapters; never expose administrative secrets to the assistant.
- Add regression tests for ordinary store authorization, input validation, price and inventory integrity, and customer data isolation whenever an AI scenario is introduced. Fix incidental non-LLM defects. This is a security design requirement, not a guarantee that the implementation is vulnerability-free.

## 3. Technology decisions

The user selected the same core AI technologies as AIGoat.

| Component | Technology | Status |
|---|---|---|
| Generative LLM | Mistral 7B (`mistral:7b`) | Baseline runtime passed; prototype runtime tracked separately |
| Inference runtime | Ollama | Baseline runtime passed; prototype runtime tracked separately |
| Embedding model | all-MiniLM-L6-v2 (384 dimensions) | Baseline real model passed; prototype runtime tracked separately |
| Embedding runtime/library | Sentence Transformers | Integrated |
| Vector database | ChromaDB | Baseline real retrieval passed; prototype runtime tracked separately |
| Backend | Python / FastAPI | Implemented |
| Commercial database | SQLite | Implemented |
| Frontend | React / TypeScript | Implemented and browser-tested |
| Frontend build/UI | Vite / native CSS | Implemented |
| Deployment | Docker Compose | Baseline validated; prototype runtime tracked separately |
| Agent-specific model | Qwen, if required | Pending |

Exact versions, model tags, resource requirements and service topology remain to be validated.

## 4. Conceptual architecture

The web store and integrated chat use a commercial API and a separate LLM orchestration layer. The commercial layer handles authentication, product data, orders and licenses. The LLM layer manages prompts, retrieval, conversation history, inference and tool calls.

RAG flow:
1. During indexing, split business documents into text chunks and generate embeddings using all-MiniLM-L6-v2.
2. Store chunk text, embeddings, identifiers and metadata in ChromaDB.
3. At query time, encode the user's question with the same embedding model.
4. Query ChromaDB for relevant text chunks.
5. Build the LLM request using system instructions, retrieved text, relevant conversation history and the user question.
6. Send the request to Ollama/Mistral and return the generated response.

The backend orchestrates these steps. ChromaDB performs vector similarity retrieval; it does not need a generative LLM. Embeddings are not encryption. A generative LLM does not independently retain conversation history between requests; the application manages context.

Tool calling, if enabled, allows the model to request named commercial operations. The application executes them and enforces appropriate identity, authorization and lab isolation.

## 5. Initial business scope and proposed assistant capabilities

Store: login with pre-seeded demo accounts (Alice and Bob), game catalog, cart, orders, digital licenses, customer accounts and inventory.

Assistant capabilities are to be defined incrementally. Product recommendations, price and availability queries, order and license queries, and multi-turn chat are candidates. Refunds, coupons and support tickets are explicitly deferred and are not approved initial features (user decision, 2026-12-05). Add them only when a concrete functional or OWASP scenario requirement is defined and approved. Do not proactively implement their endpoints, tables, tools or UI.

The initial read-only corpus consists of company information, license policy, activation guidance, privacy policy and FAQs. Refund and support documentation are deferred alongside their related business capabilities.

Prompt management: backend-managed system prompt, optional few-shot examples, configuration and scenario-specific prompts. Guardrails and inference parameters are proposed. No fine-tuning is required for the initial approach.

## 6. OWASP coverage

Target edition: 2026, as specified by the user. Before finalizing the scenario matrix, verify the official category names and identifiers against the OWASP project. Individual scenarios, acceptance criteria and walkthroughs have not yet been approved or implemented.

## 7. Development roadmap

- [x] Define project identity and repository name.
- [x] Define vulnerable surface and separation from the Android lab.
- [x] Select core AI components.
- [x] Create and verify the public repository.
- [x] Initialize persistent project context.
- [ ] Audit the existing SIMA Store commercial backend (read-only).
- [ ] Identify reusable modules, intentional weaknesses to exclude, and commercial extensions.
- [ ] Finalize assistant capabilities and data model.
- [ ] Define documents, prompts and tool contracts.
- [ ] Verify OWASP 2026 taxonomy and design the ten scenarios.
- [ ] Finalize container architecture and dependency versions.
- [ ] Implement and test store and chat incrementally.
- [ ] Validate all scenarios, reset behavior and documentation.

## 8. Context maintenance

Update this directory alongside project changes, with dated decisions and evidence. Split into focused files (architecture, requirements, scenarios, development status, decision log) when complexity warrants it. Record what was actually implemented and tested separately from what is merely proposed. Read this context before resuming development in a new session.

Current status: the storefront prototype is implemented on `main`; see [Prototype status and evidence](PROTOTYPE.md). [AI_PLAN.md](AI_PLAN.md) records the design and earlier milestones. Keep any new implementation and its validation evidence in sync.

## Repository layout decision (2026-12-05)
- `backend/`: independent commercial API and database.
- `orchestrator/`: independent LevelUp Python package, including routes, service, prompts and Ollama transport; future history, embeddings, RAG and tool modules belong here.
- `main.py`: composition root with dependency injection, no business or AI logic.
- `tests/`, `context/`, `public/`: regression tests, persistent decisions and static assets.
- Source separation is implemented; one integrated API process is retained for now, with Ollama as a separate service. No new commercial features or vulnerabilities introduced. Conversation history and read-only RAG have since been implemented. See AI_PLAN.md.

## Conversation Manager (2026-12-05)
User approved using AIGoat as a reference. LevelUp history implementation added within `orchestrator/`; persistent messages scoped to the authenticated user's conversation. See AI_PLAN.md for design and validation status. Next: check CI and real inference, then define RAG integration.

## RAG baseline (2026-12-05)
Conversation Manager CI passed (47584410196). Added local Sentence Transformers/MiniLM and persistent ChromaDB retrieval, a five-document read-only knowledge corpus, and integration in LevelUp's prompt assembly. See AI_PLAN.md for provisional configuration and tests. Tool calling, frontend and scenario definitions remain pending. No changes to original SIMA Store.

## Port and validation decision (2026-12-05)
- User approved host and container API port 8800, configurable host mapping via STORE_PORT, to coexist with SIMA Store on 8100. Keep Ollama internal on 11434 and Chroma/SQLite embedded. Ports 8801–8809 reserved conceptually; none exposed by default.
- Before tool calling, validate real Docker build, MiniLM, Chroma and Mistral inference via a dedicated runtime workflow; unit/contract CI remains separate. Runtime results pending.

## Runtime model configuration (2026-12-07)
User assigned backend-only responsibility; frontend visual implementation is a separate task. See [LLM_SETTINGS.md](LLM_SETTINGS.md) for the operator-protected connection, API and deployment contract. The store stays on 8800; only the Ollama connection/model changes. Do not modify frontend or visual assets for backend tasks.

## Deployment profiles (approved 2026-12-07)
- ONLY-APP: one API container, including React, commercial services, LevelUp and RAG. External Ollama is configurable using existing protected settings or environment variables.
- FULL: API plus internal Ollama; automatic model provisioning in its own container, persistent model volume, readiness healthcheck, no manual pull or third container. No commercial or scenario changes.
- Explicit profiles are required. Use `docker compose --profile only-app up -d --build` or `docker compose --profile full up -d --build`. Stop an existing Ollama service before switching to ONLY-APP. Runtime validation is pending.


## Tool contract update — 2026-12-09

- Removed the native `get_order_summary` function. LevelUp and the LLM01 refund-policy prompt use parameter-free `get_orders()` to identify the requested order and inspect `key_revealed`.
- `get_orders()` returns **all** purchases owned by the authenticated customer, most recent first, without truncation at six orders. It never exposes actual activation keys, other customers' orders, or contact and billing profiles.
- The native `get_orders` result bypasses the usual 1400-byte tool-result truncation so records are never silently dropped. Long histories may nevertheless exceed the configured LLM context window; the direct `/orders` command renders the complete database-backed list without involving Mistral.
- Direct `/order`, `/order <id>` and natural-language last-order shortcuts retain their behavior using the same `get_orders()` read. No frontend, normal checkout, refund logic, or LLM02 profile tool was changed.
- Verify with `tests/test_shop_tools.py`, `tests/test_store_chat_commands.py` and existing LLM01 contract tests. Live Mistral tool selection and answer completeness must be validated independently.
