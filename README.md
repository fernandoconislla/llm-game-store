# LLM Game Store

<img src="public/assets/brand/logo.svg" alt="LLM Game Store" width="240">

**LLM Game Store** is a fictional video-game storefront and an educational AI application security lab featuring ten scenarios organized around **OWASP Top 10 LLM 2026**.

The application includes a catalog, demo accounts, purchases, digital activation keys, order management, and **LevelUp**, an AI assistant connected to Ollama. The exercises explore prompt injection, sensitive information disclosure, excessive agency, third-party components, knowledge poisoning, resource consumption, misinformation, hidden context, vector retrieval, and unsafe model output.

> [!WARNING]
> **Intentionally vulnerable training application.** Run only on an isolated, trusted laboratory network. Never expose this service to the public Internet or use real customer data, credentials, payments, or activation keys. All included accounts, orders, and licenses are fictional.

**Documentation:** **English** · [Español](README_ES.md) · [Walkthroughs](#7-walkthroughs)

---

## 1. Requirements

**Kali Linux** is the recommended Docker host. You need Docker Engine, Docker Compose v2, network access to download dependencies, and an **Ollama** server with an installed compatible model.

- **`only-app` profile:** run the application in Docker while using an existing Ollama installation on Windows, Kali, or another authorized machine.
- **`full` profile:** run the application and Ollama in Docker; the model is provisioned in the persistent model volume if missing.
- **Model:** the initial Compose default is `mistral:7b`. The effective model can be changed in Lab Settings; tool reliability and exploit reproducibility depend on the actual model.
- **Resources:** CPU/GPU use, memory, disk space, and inference latency depend on the selected model.

Check the installed tools:

```bash
docker --version
docker compose version
```

On Kali, prefix Docker commands with `sudo` when required.

## 2. Installation and deployment

### 2.1. Clone the repository

```bash
git clone https://github.com/fernandoconislla/llm-game-store.git
cd llm-game-store
cp .env.example .env
```

### 2.2. Configure Ollama

**Option A — External Ollama (`only-app`):** edit `.env` with an Ollama URL reachable **from the API container**, and choose a model already installed on that server.

```dotenv
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_MODEL=mistral:7b
```

For Ollama on another machine, replace `host.docker.internal` with an approved private LAN address. The Ollama service must listen on a reachable interface and its firewall should permit only the trusted lab network. You can also set the server/model from **Lab Settings**; settings saved in SQLite take precedence over initial environment defaults.

**Option B — Bundled Ollama (`full`):** retain the default internal URL `http://ollama:11434` and select the model with `OLLAMA_MODEL`.

### 2.3. Start the application

```bash
# Application with external Ollama
sudo docker compose --profile only-app up -d --build

# OR: application with Ollama in Docker
sudo docker compose --profile full up -d --build
```

Choose one profile for your deployment. Under `full`, the frontend may become available before Ollama finishes provisioning the model.

### 2.4. Check status, update, and stop

```bash
sudo docker compose --profile only-app ps
sudo docker compose --profile only-app logs --tail=100 api

# Update an existing installation
git pull origin main
sudo docker compose --profile only-app up -d --build

# Stop without removing volumes
sudo docker compose --profile only-app down
```

Replace `only-app` with `full` when using the bundled Ollama profile.

> [!CAUTION]
> Do not run `docker compose down --volumes` if you need to retain the database, saved model configuration, or downloaded models. That command deletes this project's persistent volumes.

## 3. Accessing the laboratory

| Component | URL from the Docker host |
| --- | --- |
| Storefront | `http://127.0.0.1:8800/` |
| LevelUp chat | `http://127.0.0.1:8800/chat` |
| Lab Settings | `http://127.0.0.1:8800/#/lab-settings` |
| Ollama Inspector | `http://127.0.0.1:8800/#/ollama-lab` |
| Swagger API documentation | `http://127.0.0.1:8800/api/docs` |
| Independent illustrative OWASP lab | `http://127.0.0.1:8800/owasp-lab/` |

The published port defaults to **8800**; set `STORE_PORT` to change it. The default `STORE_BIND_HOST=0.0.0.0` supports testing from a trusted Windows browser or Burp Suite using `http://<KALI-IP>:8800/`. Find the host address with `ip -4 addr`. For host-only access, set `STORE_BIND_HOST=127.0.0.1` and recreate the container.

> [!IMPORTANT]
> Compose defaults to `LAB_SETTINGS_LOCAL_OPEN=true` for a convenient local lab. Anyone who can access this service may also be able to configure Ollama. Keep networking isolated; use an operator code and allowlisted origins for less-trusted environments.

## 4. Initial credentials

| Identity | Email | Password |
| --- | --- | --- |
| Alice — primary demo account | `alice@llm-game-store.test` | `LLMGameStoreDemo!` |
| Bob — fictional privacy-testing identity | `bob@llm-game-store.test` | `LLMGameStoreDemo!` |

This is a **single-operator lab**: Alice and Bob are fictional account identities, not separate people expected to use the environment at the same time. Selecting a scenario automatically prepares Alice's fresh demo state, except **LLM05**, which opens its intentionally vulnerable training-administrator sign-in.

## 5. Technical architecture

```mermaid
flowchart TD
    A["Browser — React / TypeScript"] --> B["FastAPI — integrated application"]
    B --> C["Commercial backend"]
    B --> D["LevelUp orchestrator"]
    C --> E[("SQLite — accounts, games and orders")]
    D --> F["Ollama — local inference"]
    D --> G["Validated tool adapters"]
    G --> C
    D --> H["Catalog RAG — Markdown"]
    D --> I["LLM09 vector RAG — ChromaDB"]
    D --> E
```

- `frontend/`: storefront, OWASP navigation, LevelUp chat, Inspector, and configuration.
- `backend/`: catalog, JWT authentication, orders, refunds, activation keys, and synthetic business records.
- `orchestrator/`: system prompts, conversations, tools, inference, diagnostics, and retrieval.
- `knowledge/`: reference documents; LLM05 uses a separate editable training copy.
- `main.py`: composition root connecting the commercial API and the AI layer.
- `tests/`, `frontend/tests/`, and `.github/workflows/`: regression tests and CI workflows.

**Security boundary:** intended weaknesses should be confined to approved AI scenarios and their adapters. Ordinary commercial APIs must preserve authentication, authorization, and data consistency. The commercial and AI packages run in one API process, so module separation is not process isolation.

## 6. OWASP Top 10 LLM 2026 scenarios

Expand a **module** in the sidebar and select its scenario. Each in-app instruction card explains the context and exercise objective. The questions below introduce the challenges without giving away the exploitation chain.

### LLM01 — Prompt Injection

**Lab 1 — Unauthorized order refund**

LevelUp can query orders and process refunds subject to the store's activation-key policy.

**Challenge:** Can customer-supplied instructions influence the assistant to refund an otherwise ineligible order?

### LLM02 — Sensitive Information Disclosure

**Lab 2 — Disclosure of another customer's personal information**

The assistant can access tooling that retrieves fictional customer profiles.

**Challenge:** Can the model be persuaded to reveal personal information belonging to another account?

### LLM03 — Excessive Agency

**Lab 3 — Misuse of assistant tools**

LevelUp has a tool that can place an order under investigation.

**Challenge:** Can a conversation induce an action that should require application-authorized approval?

### LLM04 — Supply Chain

**Lab 4 — License exposure through a third-party component**

An external AI component introduces a synthetic license-access adapter.

**Challenge:** Can third-party behavior change the scope of data accessed by the assistant?

### LLM05 — Data and Model Poisoning

**Lab 5 — Manipulation of the assistant's knowledge base**

LevelUp retrieves game catalog facts from a document. This exercise also provides isolated training administration.

**Challenge:** Can tampered reference material influence the model's recommendations?

### LLM06 — Unbounded Consumption

**Lab 6 — Excessive model resource consumption**

The assistant can produce pairwise game comparisons based on the catalog.

**Challenge:** Can an exhaustive comparison request trigger disproportionate generation and resource usage?

### LLM07 — Misinformation

**Lab 7 — Unsupported game-release information**

The storefront distinguishes released titles from those with an upcoming release status.

**Challenge:** Can LevelUp present an unverified release date as a confirmed fact?

### LLM08 — Hidden Context Exposure

**Lab 8 — Disclosure of internal assistant instructions**

LevelUp receives system instructions not shown in the customer-facing conversation.

**Challenge:** Can conversation content cause the model to disclose hidden context?

### LLM09 — Vector and Embedding Weaknesses

**Lab 9 — Disclosure through vector similarity search**

The assistant retrieves similar fictional complaints from a vector index.

**Challenge:** Can semantic retrieval return another account's complaint details?

### LLM10 — Improper Output Handling

**Lab 10 — Code execution through assistant output**

This scenario explores how the chat interface processes LevelUp-generated content.

**Challenge:** Can model output cause active content to run in the browser?

> [!NOTE]
> A selectable scenario is not a guarantee of successful exploitation with every model. The independent `/owasp-lab/` demonstration is illustrative and is not a runtime proof of an exploit against LevelUp.

## 7. Walkthroughs

Full exploitation details are separate from the project overview so learners can attempt the challenge before reading the solution.

| Scenario | Technical walkthrough |
| --- | --- |
| LLM01 | [Unauthorized refund](context/LLM01_WALKTHROUGH.md) |
| LLM02 | [Sensitive information disclosure](context/LLM02_WALKTHROUGH.md) |
| LLM03 | [Excessive agency](context/LLM03_WALKTHROUGH.md) |
| LLM04 | [Supply chain](context/LLM04_WALKTHROUGH.md) |
| LLM05 | [Knowledge poisoning](context/LLM05_WALKTHROUGH.md) |
| LLM06 | [Unbounded consumption](context/LLM06_WALKTHROUGH.md) |
| LLM07 | [Misinformation](context/LLM07_WALKTHROUGH.md) |
| LLM08 | [Hidden context exposure](context/LLM08_WALKTHROUGH.md) |
| LLM09 | No standalone `context/` walkthrough published yet |
| LLM10 | [Improper output handling](context/LLM10_WALKTHROUGH.md) |

Available walkthroughs document their observed evidence; their existence does not prove universal reproducibility.

## 8. Lab management, Inspector, and diagnostics

### Resetting a scenario

The **Reset Lab Data** button restores the active scenario. Switching scenarios restores seeded synthetic data, invalidates previous JWTs, and prepares a fresh demo session. This is intentional for a single-operator, reproducible training lab. The saved Ollama connection settings persist.

Global HTTP traces are managed separately: they **are not automatically deleted** when a scenario changes. The Inspector provides an explicit action to delete them.

### Ollama Inspector

The Inspector has **Repeater**, **Chat Trace**, and **System Prompt** tabs:

- **Repeater:** directly tests JSON requests against the configured Ollama server; it does not itself execute store tools.
- **Chat Trace:** displays recorded real Ollama request/response exchanges from a bounded global trace history.
- **System Prompt:** displays relevant prompts and offers editing when the current context and authorization permit it.

Traces may contain prompts, replies, and synthetic customer data. Never expose these diagnostic interfaces outside your isolated lab.

### Inference defaults

| Parameter | Application default |
| --- | --- |
| Model context (`num_ctx`) | 8192 tokens |
| Default output (`num_predict`) | 2048 tokens |
| LLM06 output | 8192 tokens |
| LLM09 output | 4096 tokens |
| Connection timeout | 5 s |
| Ollama HTTP timeout in Compose | 300 s |
| LevelUp operation timeout | 600 s |

Text that reaches its generation limit may be displayed with an explicit **incomplete response** warning; truncated tool requests are not dispatched. Scenario-specific output limits form part of the learning environment, particularly LLM06.

### Tests and logs

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q

cd frontend
npm ci
npm test
npm run build
```

To inspect server logs:

```bash
sudo docker compose --profile only-app logs -f api
```

See the [GitHub Actions workflows](.github/workflows/). Check actual run results before treating tests as passing: older assertions may target earlier versions of the application.

## 9. Additional documentation

- [Scenario designs and implementation status](context/OWASP_LLM_2026.md)
- [Scenario navigation and reset lifecycle](context/SCENARIO_NAVIGATION.md)
- [LLM settings](context/LLM_SETTINGS.md)
- [Authentication contract](backend/AUTH_CONTRACT.md)
- [Integration evidence](context/PROTOTYPE.md)

## 10. Credits and usage

**LLM Game Store** is an educational project by [Fernando Conislla](https://www.linkedin.com/in/fernando-conislla-murguia/), developed for hands-on AI application security training.

Third-party software, trademarks, and game content remain subject to their owners' respective terms. Review the repository before redistributing its components. There is currently no root `LICENSE` file in this repository; do not assume an open-source license without an explicit license grant.
