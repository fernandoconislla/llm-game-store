# LevelUp — AI integration

Date: 2026-12-05

## Stage 1: baseline inference
- Implemented `POST /api/ai/chat` with a JWT-authenticated user and independent single-turn requests.
- Server constructs system/user messages; uses Ollama `POST /api/chat` with `stream: false` and default model `mistral:7b`.
- System prompt in `orchestrator/prompts.py`. General video game advice only; no live commercial data or transactions. No account details or tokens sent to model.
- Dedicated `orchestrator/` layer; no database or commercial tool access from model client. No intentional vulnerabilities introduced in the ordinary store.
- Ollama separate service, internal port 11434, persistent model volume. Manual first-time model download, CPU default. Image latest tag is provisional until validated.
- Provisional defaults: temperature 0.3, context 4096 tokens, generation 512 tokens, message 2000 characters, one concurrent generation per process, 180-second read timeout. No scenario-specific defenses or vulnerabilities approved yet.
- Chat authentication, endpoint name and single-turn baseline are implementation decisions; UI not yet implemented.
- Ollama failures are returned as controlled AI errors without interrupting commercial endpoints.
- Regression tests simulate model HTTP responses, validate request/response contracts, authentication, validation and commercial independence. Live model inference and Docker not yet verified. Baseline commercial CI before this change passed (run 47579766521).

## Approved architecture decision (2026-12-05)
- Use a modular Python orchestrator with HTTPX; no LangChain, LangGraph or LlamaIndex initially.
- Separate transport, prompt assembly, conversation persistence, retrieval and tool coordination into modules as requirements arise.
- Baseline commercial and AI contract tests passed in GitHub Actions run 47581225940, commit 59c9bbf090467d574d605a9bc7b21ab360445c45. These tests simulate Ollama; live inference and Docker remain unverified.
- Next implementation: authenticated, owner-isolated persistent chat history, with reset behavior, bounded context assembly and regression tests. Implemented in Stage 2 below.

## Next stages
1. Verify RAG CI, Docker build, real MiniLM embeddings and real Mistral inference.
2. Define the OWASP scenario matrix and commercial tool contracts.
3. Implement approved commercial tools and web chat.
4. Validate scenarios, reset behavior and walkthroughs.

## Repository separation (2026-12-05)
- User requested separation of the commercial services and the AI orchestrator at repository level. The root `orchestrator/` package contains LevelUp routes, prompts, orchestration service and model transport. `backend/` contains commercial services only. Neither package imports the other.
- Root `main.py` composes both packages via the existing authentication dependency. Docker runs `main:app`; `backend.main:app` remains usable as a standalone commercial API. The integrated API paths are unchanged.
- `service.py` assembles the baseline messages and coordinates inference. `ollama.py` only handles the model HTTP transport. History and retrieval were subsequently implemented in Stages 2 and 3; tools remain pending.
- This is source-level modular separation, not separate API containers. New architecture regression tests and relocated AI contract tests require CI verification.

## Stage 2 — Conversation Manager (2026-12-05)
- Reference reviewed: AIGoat `app/models/chat_history.py` stores role/content/timestamp scoped by user and challenge for multi-turn evaluation. Its ordinary chat path is not the same as that challenge history. LevelUp instead scopes persisted messages by authenticated owner and independent conversation ID.
- Implemented `orchestrator/conversation.py` with injected SQLite transaction provider, ai_conversations and ai_messages tables, complete-turn persistence, list/read/delete and cascade on lab reset. No cross-package imports. The composition root connects the transaction and session dependencies.
- Service assembles system prompt, recent complete pairs and current message; provisional limits 20 conversations per account, 50 turns each and up to six pairs within 2,800 UTF-8 bytes. No exact tokenizer, streaming, RAG or commercial tools yet.
- Architecture CI before this change passed (run 47583635153). History CI subsequently passed on run 47584410196. Live model and Docker still unverified.

## Stage 3 — RAG baseline (2026-12-05)
- Prior conversation CI passed: run 47584410196. Reference reviewed: AIGoat app/rag/embeddings.py (lazy Sentence Transformers model), chunking.py (paragraph chunking), retrieval.py (persistent Chroma, explicit vectors), service.py (retrieval and prompt integration).
- Implemented embeddings.py, vector_store.py and rag.py in orchestrator/ and five synthetic read-only English documents in knowledge/. Uses all-MiniLM-L6-v2 (384 dimensions), normalized embeddings, Chroma cosine similarity and explicit vectors. No LangChain or external inference provider.
- Provisional decisions: CPU Torch 2.10.0, Sentence Transformers 5.2.3, ChromaDB 1.5.9; 480-character chunks, top 3, minimum similarity 0.35, 1,200-byte reference cap within existing context budget. Model revision configurable but not pinned by default. Current question only; no reranker or query rewriting. Source filenames and kb_used in response; no claim-level citation verification.
- Lazy initialization and persistent local Chroma/model cache; Docker enables RAG by default. Outside Docker disabled unless explicitly enabled. Collection fingerprint includes content and configured revision; changed documents select a new collection. Old collections may remain. Read-only initial corpus: no refunds, coupons, support tickets, real personal data or document uploads. Commercial endpoints and source separation preserved.
- New tests include real local Chroma with deterministic fake embeddings and mocked inference; actual MiniLM and Mistral responses and Docker build not yet verified. Contract CI passed on runs 47585443417 and 47585514477.

## Stage 4 — Real runtime validation
- Approved default API port 8800 (host override STORE_PORT); healthcheck and Docker exposure updated consistently.
- Added a separate Docker integration workflow on relevant main pushes and manual dispatch. Uses actual Mistral 7B and MiniLM, checks the 384-dimensional embedding and real retrieval, validates HTTP authentication, RAG response and conversation persistence, deletes its own test conversation, collects diagnostics and cleans up the isolated runner stack.
- No tool calling or additional business functionality until this workflow is validated. Runtime execution results pending; no assertion of Windows/Kali deployment or model-answer quality yet.

## Runtime Ollama configuration (2026-12-07)
Implemented server-side persistent connection/model selection, operator authorization and approved-origin discovery with immutable per-turn client snapshots; see LLM_SETTINGS.md. RAG and native tool enablement are unchanged. New regression tests pending CI; external host acceptance remains pending.

Runtime settings contract CI passed on run 47904583803. Added real Docker smoke coverage for discovering, selecting a model tag during the same conversation, API restart persistence and restore; external LAN/HTTPS and alternative model-weight tests remain pending. Frontend stays assigned separately.
