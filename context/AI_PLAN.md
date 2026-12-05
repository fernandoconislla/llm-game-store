# LevelUp — AI integration

Date: 2026-12-05

## Stage 1: baseline inference
- Implemented `POST /api/ai/chat` with a JWT-authenticated user and independent single-turn requests.
- Server constructs system/user messages; uses Ollama `POST /api/chat` with `stream: false` and default model `mistral:7b`.
- System prompt in `backend/ai/prompts.py`. General video game advice only; no live commercial data or transactions. No account details or tokens sent to model.
- Dedicated `backend/ai/` layer; no database or commercial tool access from model client. No intentional vulnerabilities introduced in the ordinary store.
- Ollama separate service, internal port 11434, persistent model volume. Manual first-time model download, CPU default. Image latest tag is provisional until validated.
- Provisional defaults: temperature 0.3, context 4096 tokens, generation 512 tokens, message 2000 characters, one concurrent generation per process, 180-second read timeout. No scenario-specific defenses or vulnerabilities approved yet.
- Chat authentication, endpoint name and single-turn baseline are implementation decisions; UI not yet implemented.
- Ollama failures are returned as controlled AI errors without interrupting commercial endpoints.
- Regression tests simulate model HTTP responses, validate request/response contracts, authentication, validation and commercial independence. Live model inference and Docker not yet verified. Baseline commercial CI before this change passed (run 47579766521).

## Next stages
1. Validate Docker and a real Mistral response.
2. Define conversation history and isolation by user.
3. Integrate Sentence Transformers (all-MiniLM-L6-v2), ChromaDB and RAG.
4. Define commercial tools only as required by approved scenarios.
5. Implement web chat and validate the OWASP scenario matrix.
