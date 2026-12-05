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
- Next implementation: authenticated, owner-isolated persistent chat history, with reset behavior, bounded context assembly and regression tests. Implementation not yet published.

## Next stages
1. Validate Docker and a real Mistral response.
2. Define conversation history and isolation by user.
3. Integrate Sentence Transformers (all-MiniLM-L6-v2), ChromaDB and RAG.
4. Define commercial tools only as required by approved scenarios.
5. Implement web chat and validate the OWASP scenario matrix.

## Repository separation (2026-12-05)
- User requested separation of the commercial services and the AI orchestrator at repository level. The root `orchestrator/` package contains LevelUp routes, prompts, orchestration service and model transport. `backend/` contains commercial services only. Neither package imports the other.
- Root `main.py` composes both packages via the existing authentication dependency. Docker runs `main:app`; `backend.main:app` remains usable as a standalone commercial API. The integrated API paths are unchanged.
- `service.py` assembles the baseline messages and coordinates inference. `ollama.py` only handles the model HTTP transport. History, retrieval and tools remain pending; no placeholder implementations are added.
- This is source-level modular separation, not separate API containers. New architecture regression tests and relocated AI contract tests require CI verification.

## Stage 2 — Conversation Manager (2026-12-05)
- Reference reviewed: AIGoat `app/models/chat_history.py` stores role/content/timestamp scoped by user and challenge for multi-turn evaluation. Its ordinary chat path is not the same as that challenge history. LevelUp instead scopes persisted messages by authenticated owner and independent conversation ID.
- Implemented `orchestrator/conversation.py` with injected SQLite transaction provider, ai_conversations and ai_messages tables, complete-turn persistence, list/read/delete and cascade on lab reset. No cross-package imports. The composition root connects the transaction and session dependencies.
- Service assembles system prompt, recent complete pairs and current message; provisional limits 20 conversations per account, 50 turns each and up to six pairs within 2,800 UTF-8 bytes. No exact tokenizer, streaming, RAG or commercial tools yet.
- Architecture CI before this change passed (run 47583635153). New history tests pending CI. Live model and Docker still unverified.
