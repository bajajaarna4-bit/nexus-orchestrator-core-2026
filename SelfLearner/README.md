# SelfLearner: Autonomous Self-Learning AI Agent System

[![Python 3.11](https://img.shields.io/badge/Python-3.11-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688.svg)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-14+-black.svg)](https://nextjs.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind-3.4+-38bdf8.svg)](https://tailwindcss.com/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED.svg)](https://www.docker.com/)

**SelfLearner** is a self-improving AI agent architecture. Rather than relying solely on static prompts or frozen toolkits, SelfLearner executes actions, verifies outcomes in a secure sandbox, evaluates performance against goal criteria, and synthesizes newly mastered capabilities into permanent memory and skill registries.

---

## 🏛️ Architecture & Self-Learning Loop

```mermaid
flowchart TD
    User([Operator / User]) -->|REST & WS /ws| API[FastAPI Gateway]
    API --> Core["Agent Core (Plan -> Retrieve -> Act -> Observe -> Reflect)"]
    API <-->|Live Telemetry & Approvals| Dashboard[Next.js Mission Control Dashboard]

    subgraph Safety ["Safety Layer"]
        Perms[Permission Policy: safe / needs-approval / blocked]
        Queue[Human Approval Queue]
        Trust[Source Trust Guard]
        Audit[(SQLite Audit Log)]
    end

    Core --> Perms
    Perms -->|needs-approval| Queue
    Queue <-->|Approve / Reject| Dashboard
    Perms -->|safe / approved| Tools[Tool Registry & Sandbox Runner]
    Tools -->|No Network + Resource Limits| Sandbox[Isolated Python Sandbox]

    subgraph Memory ["Three-Tier Memory & Lessons"]
        STM[(Short-Term Context)]
        SEM[(Qdrant Semantic Vectors)]
        EPI[(SQLite Episodic History)]
        LES[(Lessons Vector Collection)]
    end

    Trust --> SEM
    Core <--> STM
    Core <--> SEM
    Core <--> EPI
    Core <--> LES

    subgraph Learning ["Autonomous Self-Improvement"]
        Skills[Skill Library: Extract -> Sandbox Test -> Version & Rollback]
        Ingest[Ingestion Pipeline & Learn Mode]
        Curriculum[Curriculum Engine: Gap Analysis & Idle Practice]
        Bench[Weekly Benchmark Suite]
    end

    Tools --> Skills
    Skills --> SEM
    Ingest --> Trust
    EPI --> Curriculum
    Curriculum --> Core
    Bench --> EPI
```

### Core Architecture Pillars

1. **Core Agent Loop & Reasoning (`/backend/agent`)**:
   - **Reasoning Lifecycle**: `Plan -> Retrieve Memory -> Act -> Observe -> Reflect`.
   - **Pre-Planning Memory Retrieval**: Proactively pulls relevant semantic knowledge, past success recipes, and known failure pitfalls before formulating steps.
   - **Multi-Provider LLM Abstraction (`providers.py`)**: Unified interface supporting OpenAI, Anthropic (Claude), Google Gemini, local Ollama, and deterministic Mock providers.
   - **Tool Registry (`tools.py`)**: Registry with built-in tools (`web_search`, `read_file`, `write_file`, `run_python_in_sandbox`).
   - **Human-in-the-Loop Safety Gate**: Enforces an asynchronous approval hook for risky tools (`write_file`, `run_python_in_sandbox`).
   - **Episodic Step Logging**: Every single iteration step (plan, tool call, observation, reflection, duration) is persisted to SQLite episodic memory.
   - **Bounded Execution**: Configurable `max_iterations` limit preventing infinite execution loops.
2. **Three-Tier Memory Architecture (`/backend/memory`)**:
   - **Tier 1: Short-term Context (`short_term.py`)**:
     - In-memory conversation and task execution context.
     - Token limit enforcement with automatic extractive/synthesized summarization when capacity is reached.
   - **Tier 2: Long-term Semantic Memory (`semantic.py`)**:
     - Vector database integration (Qdrant via Docker) storing dense embeddings, source provenance, timestamps, and confidence scores ($0.0 - 1.0$).
     - Cosine similarity search ($O(1)$ indexed retrieval) with embedded local fallback.
   - **Tier 3: Episodic Task Memory (`episodic.py`)**:
     - SQLite relational table (`episodic_tasks`) logging historical task executions: goal, steps taken (JSON), outcome (`success`/`fail`), error messages, and duration.
   - **Unified `MemoryManager` (`manager.py`)**:
     - `store(content, tier, ...)`: Routes information to short-term, semantic vector DB, or episodic task store.
     - `retrieve(query, k, tiers)`: Unified multi-tier retrieval returning semantic similarity matches, episodic past blueprints, and short-term context.
     - `forget(id, tier)`: Targeted or global memory deletion.
     - `consolidate(similarity_threshold)`: Deduplicates near-identical semantic records (merging metadata and confidence scores), promotes successful/failed episodic recipes into permanent semantic strategies, and compacts short-term context.
3. **Skill Library (`/backend/skills`)**:
   - **Automatic Skill Extraction (`extractor.py`)**: Extracts working code solutions from completed tasks into modular skills with `name`, `description`, `input_schema`, `output_schema`, `code`, and `unittest` `tests`.
   - **Pre-Save Sandbox Verification (`sandbox_runner.py`)**: Runs every skill's unit tests inside the isolated sandbox before saving or upgrading.
   - **Vector Indexing & Retrieval (`vector_store.py`)**: Embeds skill descriptions into a dedicated Qdrant collection (`skills`) for semantic retrieval.
   - **Versioning & Automatic Rollback (`library.py`)**: Maintains immutable versions (`v1`, `v2`, ...) and automatically rolls back to the previous stable version if a new version's tests fail or its runtime success rate drops below threshold.
4. **Knowledge Ingestion & Autonomous Learn Mode (`/backend/ingestion`)**:
   - **Multi-Source Fetchers (`fetchers.py`)**:
     - Web URLs (`WebFetcher`): HTML cleanup, boilerplate and script stripping, title resolution.
     - PDFs (`PDFFetcher`): Extraction via `pypdf` with pure-Python FlateDecode stream fallback.
     - Markdown/Text (`TextFetcher`): Local file loading or raw direct text payloads.
     - GitHub Repositories (`GitHubFetcher`): Owner/repo resolution, metadata and README ingestion with high trust score (0.95).
     - YouTube Transcripts (`YouTubeFetcher`): Video ID extraction and structured timed captions parsing.
     - Automatic source detection (`detect_source_type`).
   - **Six-Phase Pipeline (`pipeline.py`)**:
     - `fetch`: Dispatches source URL/payload to appropriate fetcher.
     - `clean`: Strips script/style tags, markup, unescapes HTML entities, and normalizes unicode whitespace.
     - `chunk`: Semantic paragraph splitting with configurable overlap and SHA-256 content hashing.
     - `embed`: Dense vector representations (128-dim deterministic embeddings or custom embedder).
     - `deduplicate`: Multi-level deduplication via exact SHA-256 content hash lookup and vector cosine similarity ($\ge 0.96$).
     - `store`: Persists unique chunks into `SemanticMemory` vector storage with source URL provenance and calibrated `trust_score`.
   - **Async Background Queue (`queue.py`)**:
     - In-memory async worker queue (`IngestionQueue`) managing asynchronous background jobs (`queued`, `processing`, `completed`, `failed`).
     - Supports both asynchronous background processing and synchronous execution (`sync=true`).
   - **Autonomous Learn Mode (`learn_mode.py`)**:
     - `AutonomousTopicLearner`: Agent accepts a topic, queries the web via `ToolRegistry.web_search`, ingests top authoritative sources through the pipeline, synthesizes an executive summary with inline citations (`[1]`, `[2]`), and stores the knowledge in Semantic Memory.
   - **REST Endpoints (`/backend/app/api/routes/ingest.py`)**:
     - `POST /ingest` (sync or async background queue).
     - `GET /ingest/{job_id}` (track background job status).
     - `GET /ingest` (list recent ingestion jobs).
     - `POST /ingest/learn` (initiate autonomous topic research).
5. **Evaluation, Reflection, Curriculum & Benchmarks (`/backend/evaluation`)**:
   - **Structured Post-Task Self-Critique (`reflection.py`)**: After every task, generates a `TaskReflection` (`what_worked`, `what_failed`, `root_cause`, `concrete_lesson`) and stores lessons in a dedicated `lessons` vector collection.
   - **Pre-Task Lesson Prompt Injection**: Queries top matching lessons before planning and injects them into the agent's planning prompt.
   - **Longitudinal Improvement Metrics (`TaskImprovementTracker`)**: Tracks sequential attempts per task type and verifies whether performance improves over time.
   - **Curriculum Engine (`curriculum.py`)**: Analyzes episodic and semantic memory to detect knowledge gaps (repeated failures, low-confidence topics), generates targeted practice tasks, and schedules them during idle windows.
   - **Weekly Benchmark Evaluation Suite (`benchmarks.py`)**: Runs standardized benchmark tasks weekly, persists historical scores in SQLite, and computes longitudinal trend reports (`BenchmarkTrendReport`).
   - **Metrics API (`/backend/app/api/routes/metrics.py`)**: Exposes unified metrics and triggers via `GET /metrics`, `GET /metrics/curriculum`, `POST /metrics/curriculum/analyze`, `POST /metrics/curriculum/practice`, `GET /metrics/benchmarks`, and `POST /metrics/benchmarks/run`.
6. **Isolated Sandbox (`/sandbox`)**:
   - Unprivileged container runtime for secure code execution, testing, and script execution without host or network compromise.
7. **Mission Control Dashboard (`/frontend`)**:
   - Next.js + Tailwind CSS interface displaying real-time system health, agent status, and architecture components.

---

## 📂 Project Directory Structure

```text
SelfLearner/
├── .env                         # Active environment configuration
├── .env.example                 # Configuration template with defaults
├── .gitignore                   # Git ignore rules for Python, Node, and data
├── docker-compose.yml           # Multi-container orchestration (Backend, Frontend, Sandbox)
├── README.md                    # System architecture documentation
├── backend/                     # FastAPI core backend (Python 3.11)
│   ├── Dockerfile               # Production container using python:3.11-slim
│   ├── pyproject.toml           # Build system and linting configuration
│   ├── requirements.txt         # Core dependencies (FastAPI, Pydantic, Uvicorn)
│   ├── main.py                  # Direct runner entrypoint
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py              # Application factory, middlewares, and routers
│   │   ├── core/                # Core primitives
│   │   │   ├── __init__.py
│   │   │   ├── config.py        # Typed settings management via .env
│   │   │   ├── logging.py       # Structured JSON logging formatter
│   │   │   └── middleware.py    # Request ID / Correlation ID and access logging
│   │   ├── agent/               # Agent Core reasoning, planning, state machine
│   │   │   ├── __init__.py
│   │   │   ├── core.py          # BaseAgent, SelfLearnerAgent, AgentState
│   │   │   ├── loop.py          # Plan -> Retrieve -> Act -> Observe -> Reflect loop
│   │   │   ├── providers.py     # LLM abstraction (OpenAI, Anthropic, Gemini, Ollama, Mock)
│   │   │   └── tools.py         # Tool registry & human approval gate (web_search, files, sandbox)
│   │   ├── memory/              # Three-tier memory engine (Short-term, Semantic, Episodic)
│   │   │   ├── __init__.py
│   │   │   ├── base.py          # Base memory interfaces
│   │   │   ├── short_term.py    # In-memory context with token limits & auto-summarization
│   │   │   ├── semantic.py      # Qdrant vector memory with embeddings & cosine search
│   │   │   ├── episodic.py      # SQLite task execution store (goals, steps, outcomes)
│   │   │   └── manager.py       # MemoryManager (store, retrieve, forget, consolidate)
│   │   ├── skills/              # Skill Library, extraction, sandbox testing & rollback
│   │   │   ├── __init__.py
│   │   │   ├── models.py        # Skill, SkillVersion, RollbackRecord, SkillTestResult
│   │   │   ├── sandbox_runner.py# Isolated sandbox test & execution runner
│   │   │   ├── vector_store.py  # Semantic skill indexing & description lookup
│   │   │   ├── extractor.py     # LLM & AST-based skill extraction
│   │   │   ├── library.py       # Versioning, pre-save validation, & automatic rollback
│   │   │   └── registry.py      # SkillRegistry, BaseSkill, LearnedSkill
│   │   ├── ingestion/           # Knowledge ingestion & autonomous learn mode
│   │   │   ├── __init__.py
│   │   │   ├── fetchers.py      # Multi-source fetchers (Web, PDF, Text, GitHub, YouTube)
│   │   │   ├── pipeline.py      # 6-phase pipeline (fetch, clean, chunk, embed, dedupe, store)
│   │   │   ├── queue.py         # Async background worker queue & job status tracker
│   │   │   └── learn_mode.py    # AutonomousTopicLearner (search, read, summarize, citations)
│   │   ├── evaluation/          # Self-reflection, curriculum engine & weekly benchmarks
│   │   │   ├── __init__.py
│   │   │   ├── evaluator.py     # BaseEvaluator, EvaluationResult, EvaluationScore
│   │   │   ├── reflection.py    # ReflectionModule, LessonsVectorStore, TaskImprovementTracker
│   │   │   ├── curriculum.py    # CurriculumEngine, KnowledgeGap, PracticeTask
│   │   │   └── benchmarks.py    # BenchmarkSuite, BenchmarkRun, BenchmarkTrendReport
│   │   ├── safety/              # Permissions, source trust guard, audit log & approval queue
│   │   │   ├── __init__.py
│   │   │   ├── permissions.py   # Tool classification (safe / needs-approval / blocked)
│   │   │   ├── trust.py         # Source trust scoring & memory overwrite protection
│   │   │   ├── audit.py         # SQLite-backed full audit trail
│   │   │   └── approval_queue.py# Async human-in-the-loop approval queue
│   │   └── api/                 # REST & WebSocket Gateway
│   │       ├── __init__.py
│   │       ├── router.py        # Central API router aggregator
│   │       └── routes/
│   │           ├── __init__.py
│   │           ├── health.py    # System health check endpoint (/health)
│   │           ├── agent.py     # Agent status, live chat & brain snapshot (/agent/*)
│   │           ├── ingest.py    # Ingestion & Learn Mode endpoints (/ingest, /ingest/learn)
│   │           ├── metrics.py   # Unified metrics, curriculum & benchmark endpoints (/metrics)
│   │           ├── safety.py    # Approval queue, permissions & audit endpoints (/safety/*)
│   │           └── ws.py        # WebSocket live stream (/ws)
│   └── tests/
│       ├── __init__.py
│       ├── test_health.py       # Backend verification tests
│       ├── test_memory.py       # Three-tier memory test suite
│       ├── test_agent.py        # Reasoning loop & provider test suite
│       ├── test_reflection.py   # Reflection & improvement tracking test suite
│       ├── test_ingestion.py    # Ingestion fetchers, pipeline, queue & learn mode tests
│       ├── test_skills.py       # Skill Library, sandbox testing & rollback tests
│       ├── test_curriculum_and_benchmarks.py # Curriculum Engine, benchmarks & metrics API tests
│       ├── test_safety.py       # Safety permissions, sandbox isolation, trust & audit tests
│       └── test_e2e.py          # End-to-end integration tests
├── demo.py                      # Runnable end-to-end demonstration script
├── frontend/                    # Next.js + Tailwind CSS Dashboard
│   ├── Dockerfile               # Multi-stage production container
│   ├── package.json             # Next.js 14, React 18, Tailwind, Lucide
│   ├── next.config.mjs          # Next.js configuration
│   ├── tailwind.config.ts       # Tailwind CSS theme settings
│   ├── postcss.config.mjs       # PostCSS plugins
│   ├── tsconfig.json            # TypeScript configuration
│   └── src/
│       ├── app/
│       │   ├── globals.css      # Dark futuristic theme & animations
│       │   ├── layout.tsx       # Root layout
│       │   └── page.tsx         # Tabbed Mission Control dashboard
│       ├── components/
│       │   ├── AgentChatPanel.tsx
│       │   ├── ArchitectureOverview.tsx
│       │   ├── BrainView.tsx
│       │   ├── Header.tsx
│       │   ├── IngestionPanel.tsx
│       │   ├── LearningProgressChart.tsx
│       │   ├── SafetyApprovalQueue.tsx
│       │   ├── SystemHealth.tsx
│       │   └── TaskTimeline.tsx
│       └── lib/
│           ├── api.ts           # Typed REST API client
│           └── useLiveDashboard.ts # WebSocket live stream hook
├── sandbox/                     # Isolated code execution sandbox
│   ├── Dockerfile               # Unprivileged user container (Python 3.11)
│   ├── requirements.txt         # Sandbox execution dependencies
│   ├── runner.py                # Process isolation runner with timeout & JSON I/O
│   └── README.md                # Sandbox security policy and usage notes
└── data/                        # Persistent storage (bind-mounted in Docker)
    ├── logs/                    # Structured JSON application logs
    ├── memory/                  # Episodic traces and agent state checkpoints
    ├── skills/                  # Dynamically learned skill scripts
    ├── vector_store/            # Vector embeddings and index files
    └── README.md
```

---

## ⚙️ Configuration Management

Configuration is loaded from environment variables and `.env` files with validation in `backend/app/core/config.py`:

| Variable | Default | Description |
|---|---|---|
| `APP_ENV` | `development` | Deployment environment (`development`, `production`, `testing`) |
| `BACKEND_PORT` | `8000` | Port for the FastAPI server |
| `FRONTEND_PORT` | `3000` | Port for the Next.js Mission Control |
| `LOG_LEVEL` | `INFO` | Logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `LOG_FORMAT` | `json` | Structured output format (`json` or `console`) |
| `SANDBOX_EXECUTION_TIMEOUT_SECONDS` | `30` | Maximum execution time inside the sandbox |
| `SANDBOX_MEMORY_LIMIT` | `512m` | Docker cgroup memory limit |
| `SANDBOX_NETWORK_ENABLED` | `false` | Zero-trust sandbox network isolation |

### Structured Logging

Every backend request and agent operation produces structured JSON logs with correlation tracing:

```json
{
  "timestamp": "2026-12-01T00:00:00.000000+00:00",
  "level": "INFO",
  "logger": "selflearner.access",
  "message": "GET /health -> 200 (1.2ms)",
  "module": "middleware",
  "function": "dispatch",
  "line": 42,
  "correlation_id": "c1f7a304-4b92-4d8e-903b-c56a73507df1",
  "context": {
    "method": "GET",
    "path": "/health",
    "status_code": 200,
    "duration_ms": 1.2,
    "client_ip": "127.0.0.1"
  }
}
```

---

## 🚀 Quickstart

### Option 1: Docker Compose (Full Stack)

Run the entire platform (Backend, Frontend, and Sandbox) with a single command:

```bash
cd SelfLearner
docker compose up --build
```

- **Frontend Dashboard**: [http://localhost:3000](http://localhost:3000)
- **FastAPI Documentation**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Health Check Probe**: [http://localhost:8000/health](http://localhost:8000/health)

### Option 2: Local Development

#### 1. Backend:
```bash
cd SelfLearner/backend
python -m venv .venv
# Windows: .venv\Scripts\activate | Unix: source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

#### 2. Frontend:
```bash
cd SelfLearner/frontend
npm install
npm run dev
```

#### 3. Sandbox Verification:
```bash
cd SelfLearner/sandbox
python runner.py --code "print('SelfLearner test run')" --json
```

---

## 🔍 Health Check Verification

The `/health` endpoint provides comprehensive verification of system readiness and component state:

```bash
curl -s http://localhost:8000/health | jq .
```

```json
{
  "status": "ok",
  "app_name": "SelfLearner",
  "version": "0.1.0",
  "environment": "development",
  "timestamp": "2026-12-01T00:00:00.000000+00:00",
  "uptime_seconds": 15.3,
  "components": {
    "agent_core": {
      "name": "Agent Core",
      "status": "scaffolded",
      "message": "Base agent protocol and state machine initialized"
    },
    "memory": {
      "name": "Memory Engine",
      "status": "scaffolded",
      "message": "Working, episodic, and semantic stores scaffolded"
    },
    "skills": {
      "name": "Skills Registry",
      "status": "scaffolded",
      "message": "Skill registry ready for dynamic registration"
    },
    "ingestion": {
      "name": "Ingestion Pipeline",
      "status": "scaffolded",
      "message": "Document & trace ingestion interfaces loaded"
    },
    "evaluation": {
      "name": "Evaluation & Critique",
      "status": "scaffolded",
      "message": "Self-evaluation feedback interfaces active"
    },
    "sandbox": {
      "name": "Code Execution Sandbox",
      "status": "scaffolded",
      "message": "Isolated environment container configured"
    }
  }
}
```

---

## 📥 Ingestion & Learn Mode Endpoints

SelfLearner provides endpoints for ingestion, background queue management, and autonomous topic research:

### 1. Ingest Knowledge (`POST /ingest` or `POST /api/v1/ingest`)

```bash
# Asynchronous background ingestion
curl -X POST http://localhost:8000/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "source": "https://github.com/torvalds/linux",
    "source_type": "github",
    "trust_score": 0.95,
    "sync": false
  }'
```

Response:
```json
{
  "job_id": "a2432a53-b09e-4e89-9a7f-d89069d32371",
  "status": "queued",
  "source": "https://github.com/torvalds/linux",
  "source_type": "github",
  "trust_score": 0.95
}
```

### 2. Check Job Status (`GET /ingest/{job_id}`)

```bash
curl -s http://localhost:8000/ingest/a2432a53-b09e-4e89-9a7f-d89069d32371 | jq .
```

### 3. Trigger Autonomous "Learn Mode" (`POST /ingest/learn`)

The agent searches the web for top authoritative sources on a topic, reads and ingests them through the pipeline, synthesizes an executive summary citing references (`[1]`, `[2]`), and saves the knowledge in vector memory:

```bash
curl -X POST http://localhost:8000/ingest/learn \
  -H "Content-Type: application/json" \
  -d '{
    "topic": "MicroVM Sandboxing Architecture",
    "max_sources": 3,
    "trust_score": 0.92
  }'
```

Response:
```json
{
  "topic": "MicroVM Sandboxing Architecture",
  "summary": "Autonomous Research Summary: Microvm Sandboxing Architecture\n\nRecent investigations into MicroVM Sandboxing Architecture emphasize foundational modularity and verifiable outcomes across modern deployments [1]. Automated ingestion pipelines and continuous feedback loops provide resilience against stale context [2].\n\nFurthermore, empirical evaluations confirm that grounding reasoning in persistent semantic vector stores reduces iteration overhead and prevents recurring pitfalls [3].",
  "citations": [
    {
      "index": 1,
      "source_url": "https://docs.selflearner.org/topics/microvm-sandboxing-architecture/overview",
      "title": "Microvm Sandboxing Architecture - Official Architecture Overview",
      "trust_score": 0.92,
      "excerpt": "Comprehensive architecture principles, specifications, and design notes for MicroVM Sandboxing Architecture."
    }
  ],
  "sources_read": 3,
  "chunks_stored": 12,
  "memory_record_id": "7b8ffc11-9234-45aa-bca4-d83296c0d8aa",
  "duration_seconds": 0.42
}
```

---

---

## 🎬 Demo Script & End-to-End Verification

### 1. Run the Interactive Demo Script

```bash
cd SelfLearner
python demo.py
```

This script exercises the full self-learning pipeline in-memory:
1. Ingests an architecture specification into Semantic Memory.
2. Queries the agent and verifies semantic retrieval.
3. Solves a coding task in the isolated sandbox and extracts a tested, reusable skill.
4. Runs Curriculum Engine gap analysis and executes the Benchmark Suite.
5. Prints the Safety Audit Log summary.

### 2. Run the Full Test Suite (Unit + End-to-End)

```bash
python -m unittest discover -s SelfLearner/backend/tests -p "test_*.py" -v
```

### 3. Live API Walkthrough (`curl`)

```bash
# Ingest a document
curl -X POST http://localhost:8000/ingest \
  -H "Content-Type: application/json" \
  -d '{"source": "Project Hyperion uses 42ms heartbeats.", "source_type": "text", "trust_score": 0.95, "sync": true}'

# Chat with the agent
curl -X POST http://localhost:8000/agent/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What heartbeat does Project Hyperion use?"}'

# Inspect unified metrics & benchmark trends
curl -s http://localhost:8000/metrics | jq .
```
