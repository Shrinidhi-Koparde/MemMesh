# MemoryMesh

**Conflict-Aware, Bitemporal Long-Term AI Memory Engine** *(SNH-AI-03)*

---

## 1. Problem Statement

Conventional AI memory systems follow a naive `STORE -> RETRIEVE -> GENERATE` pattern. When facts change over time, conflict across environments (`staging` vs `production`), originate from sources with varying reliability, or arrive late out of chronological order, traditional systems blindly overwrite history or return contradictory, hallucinated answers without provenance.

## 2. Proposed Solution

**MemoryMesh** replaces naive overwriting with a deterministic-first, conflict-aware, bitemporal memory pipeline:

`EXTRACT -> NORMALIZE -> RESOLVE ENTITY -> DETECT CONFLICT -> TEMPORAL REASONING -> DECISION -> STORE -> RETRIEVE -> VERIFY EVIDENCE -> GENERATE ANSWER`

Every memory operation produces an explainable decision (`ADD`, `UPDATE`, `SUPERSEDE`, `COEXIST`, `REJECT`, or `FLAG`), preserves historical states, tracks source provenance separately from extraction confidence, and performs bounded multi-hop graph reasoning with explicit abstention when evidence is missing.

## 3. Core Innovation

1. **Explainable 6-Way Conflict Decision Engine**: Distinguishes migrations (`SUPERSEDE`), multi-environment/non-overlapping truths (`COEXIST`), duplicates (`REJECT`), explicit corrections (`UPDATE`), and unresolved contradictions (`FLAG`). Never relies on "latest statement wins".
2. **True Bitemporal Semantics**: Tracks **Valid Time** (`[valid_from, valid_to)`) separately from **Transaction Time** (`[recorded_at, invalidated_at)`), distinguishing *"What was true on February 20?"* from *"What did MemoryMesh know on February 20?"*.
3. **Deterministic-First Efficiency**: Runs entity normalization, duplicate detection, conflict classification, temporal interval arithmetic, confidence decomposition, and bounded NetworkX graph traversal with **0 local neural models** and **0 LLM calls by default**.
4. **Provenance & Evidence-Backed Abstention**: Every claim links to its raw origin (`sources`) and immutable transition log (`memory_events`), and queries abstain explicitly instead of fabricating answers.

## 4. System Architecture Diagram

```
+-----------------------------------------------------------------------+
|                    React + TypeScript + Tailwind UI                   |
|  Overview | Memory Studio | Conflicts | Graph | Temporal | Provenance |
+-----------------------------------+-----------------------------------+
                                    | HTTPS / Bearer JWT
                                    v
+-----------------------------------------------------------------------+
|                       FastAPI Backend (/api/*)                        |
|  Auth & RBAC | Rate Limiter | Security Headers | Prompt-Inj Guard     |
+-----------------------------------+-----------------------------------+
                                    |
        +---------------------------+---------------------------+
        v                                                       v
+-------------------------------+               +-------------------------------+
|   Ingestion & Conflict Engine |               |  Bitemporal & Graph Retrieval |
| - Extraction (Rules + Opt LLM)|               | - Query Norm & Intent         |
| - Entity Resolution           |               | - Valid/Tx Time Slice Filter  |
| - Predicate Normalization     |               | - Bounded NetworkX Traversal  |
| - Conflict Decision Engine    |               | - Evidence Ranking & Abstain  |
+---------------+---------------+               +---------------+---------------+
                |                                               |
                +-----------------------+-----------------------+
                                        v
+-----------------------------------------------------------------------+
|             PostgreSQL (SQLAlchemy 2.x + Alembic Migrations)          |
| users | entities | entity_aliases | claims | sources | conflicts      |
| memory_relationships | memory_events | audit_logs | operation_metrics |
+-----------------------------------------------------------------------+
```

## 5. Technology Stack

- **Backend**: Python 3.11, FastAPI 0.115.12, Pydantic 2.11.3, SQLAlchemy 2.0.40, Alembic 1.15.2, psycopg 3.2.6
- **Database**: PostgreSQL 19 (local development) / PostgreSQL 18 (Render hosted target)
- **Graph & Retrieval**: NetworkX 3.4.2 (bounded BFS traversal), PostgreSQL `tsvector` GIN full-text index + deterministic lexical scoring
- **Security**: Argon2id (`argon2-cffi`), PyJWT (`HS256`), sliding-window rate limiter, server-side RBAC, owner-isolated queries
- **Frontend**: React 19, TypeScript 5.7, Vite 6.4, Tailwind CSS v4, React Flow (`@xyflow/react`), Recharts
- **Testing**: Pytest 8.3.5, FastAPI `TestClient`, Vitest 3.2.7 + React Testing Library

## 6. Feature List

- Natural-language & structured fact ingestion with deterministic extraction (and optional validated OpenAI/Gemini fallback)
- Deterministic-first entity resolution with distinct-identifier protection (`Server A` vs `Server B`)
- 6-way explainable conflict decision engine (`ADD`, `UPDATE`, `SUPERSEDE`, `COEXIST`, `REJECT`, `FLAG`)
- Bitemporal valid-time and transaction-time historical queries
- Provenance tracking separating `source_reliability`, `extraction_confidence`, and `verification_status`
- Bounded, cycle-free multi-hop NetworkX graph reasoning and interactive React Flow visualization
- Explicit evidence-backed abstention and prompt-injection screening
- Multi-user isolation, Argon2id password hashing, JWT authentication, rate limiting, and audit logging

## 7. Conflict Decision Explanation

| Decision | When Applied | Example |
|----------|--------------|---------|
| `ADD` | No competing claims exist for `(subject, predicate)` | First time storing `Server A uses Python 3.10` |
| `UPDATE` | Explicit correction updates an existing claim while logging history | `Correction: Server A uses Python 3.10.14` |
| `SUPERSEDE` | Confirmed state transition/migration replaces current fact while preserving history | `Server A migrated to Python 3.12 in production on Feb 15` |
| `COEXIST` | Different context or non-overlapping validity period | `staging` (`3.10`) vs `production` (`3.12`) |
| `REJECT` | Exact duplicate in same context and overlapping interval | Submitting `Alice works at Acme.` twice |
| `FLAG` | Unresolved contradiction in same context & overlapping period | `3.12` vs `3.11` in production during the same period |

## 8. Bitemporal Memory Explanation

MemoryMesh stores two orthogonal time dimensions on every claim (`[start, end)` half-open intervals):
- **Valid Time (`valid_from`, `valid_to`)**: When the fact was true in the real world.
- **Transaction Time (`recorded_at`, `invalidated_at`)**: When MemoryMesh learned or superseded the fact.

If on March 1 a user reports *"Our production server migrated to Python 3.12 on February 15"*:
- `valid_from = 2026-02-15`, `recorded_at = 2026-03-01`
- Querying *"What was true on February 20?"* (`as_of_valid=2026-02-20`) returns **Python 3.12**.
- Querying *"What did MemoryMesh know on February 20?"* (`as_of_transaction=2026-02-20`) returns **Python 3.10** (because the migration wasn't recorded until March 1).

## 9. Database Schema Overview

Normalized PostgreSQL schema with UUID primary keys, foreign-key constraints, composite indexes, and Alembic migrations (`backend/alembic/versions/0001_initial_schema.py`):
- `users`, `entities`, `entity_aliases`, `sources`, `claims`, `conflicts`, `memory_relationships`, `memory_events`, `audit_logs`, `operation_metrics`.

See [DATABASE_SCHEMA.md](file:///D:/Antigravity_CLI_Projects/MemoryMesh/docs/DATABASE_SCHEMA.md) for full details.

## 10. Project Folder Structure

```
MemoryMesh/
├── .env.example
├── .gitignore
├── render.yaml
├── README.md
├── backend/
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/0001_initial_schema.py
│   ├── app/
│   │   ├── main.py
│   │   ├── core/          (config, database, security, rate_limit, logging)
│   │   ├── models/        (SQLAlchemy 2.x ORM models)
│   │   ├── schemas/       (Pydantic v2 request/response schemas)
│   │   ├── services/      (extraction, entity_resolution, predicate_norm, temporal, conflict_engine, ingestion, retrieval, llm_client)
│   │   └── api/           (auth, memory, admin, health, deps)
│   ├── benchmarks/        (dataset.py, run_benchmark.py)
│   ├── tests/             (pytest unit, security & integration suites)
│   └── requirements.txt
├── frontend/
│   ├── .env.example
│   ├── vercel.json
│   ├── package.json
│   └── src/
│       ├── api/client.ts
│       ├── types/memory.ts
│       ├── components/    (AuthPanel, SystemOverview, MemoryStudio, ConflictIntelligence, MemoryGraph, TemporalExplorer, ProvenanceExplorer, MemoryAgent)
│       └── test/App.test.tsx
└── docs/
    ├── ARCHITECTURE.md
    ├── DATABASE_SCHEMA.md
    ├── API_DOCUMENTATION.md
    ├── SECURITY_AUDIT.md
    ├── TESTING_AND_BENCHMARKS.md
    ├── DEPLOYMENT.md
    └── benchmark_results.json
```

## 11. Installation Instructions

### Prerequisites
- Python 3.11+
- Node.js 20+ (tested on v24.11.0 / npm 11.6.1)
- PostgreSQL 19 locally (or PostgreSQL 16–18 for hosted environments)

### Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Frontend Setup
```powershell
cd frontend
npm.cmd install
```

## 12. PostgreSQL Configuration

Create the local `memorymesh` database on PostgreSQL (`localhost:5432`, user `postgres`):
```sql
CREATE DATABASE memorymesh;
```

## 13. Environment Variable Configuration

Copy `.env.example` to `.env` at the project root (or `backend/.env`) and set real local values (never commit `.env`):
```env
DATABASE_URL=postgresql+psycopg://postgres:<YOUR_POSTGRES_PASSWORD>@localhost:5432/memorymesh
JWT_SECRET_KEY=<RANDOM_SECRET_AT_LEAST_32_CHARS>
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
LLM_PROVIDER=none
```
For the frontend, optionally copy `frontend/.env.example` to `frontend/.env.local`.

## 14. Backend Startup Commands

Run Alembic migrations and start FastAPI:
```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

## 15. Frontend Startup Commands

```powershell
cd frontend
npm.cmd run dev
```
Open `http://localhost:5173`.

## 16. API Documentation

Full endpoint documentation is in [API_DOCUMENTATION.md](file:///D:/Antigravity_CLI_Projects/MemoryMesh/docs/API_DOCUMENTATION.md). Interactive OpenAPI docs are available in non-production environments at `http://127.0.0.1:8000/docs`.

## 17. Example API Requests

```bash
# 1. Register
curl -X POST http://127.0.0.1:8000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"alice@example.com","username":"alice","password":"StrongPassword123!"}'

# 2. Ingest Memory
curl -X POST http://127.0.0.1:8000/api/memory/add \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"content":"Server A migrated to Python 3.12 in production on February 15, 2026.","source_type":"user"}'

# 3. Historical / Bitemporal Query
curl -X POST http://127.0.0.1:8000/api/memory/query \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"question":"What Python version did Server A use in production?","as_of_valid":"2026-01-15"}'
```

## 18. Example Conflict Scenarios

- **Case 1 (`SUPERSEDE`)**: `Server A uses Python 3.10 in production.` -> `Server A migrated to Python 3.12 in production on February 15.` -> Old claim marked `superseded` (`valid_to=Feb 15`), new claim `active`.
- **Case 2 (`COEXIST`)**: `Server A uses Python 3.10 in staging.` -> `Server A uses Python 3.12 in production.` -> Both remain `active`.
- **Case 3 (`FLAG`)**: `Server A uses Python 3.12 in production.` -> `Server A uses Python 3.11 in production during the same period.` -> Unresolved `Conflict` created for human review.
- **Case 4 (`REJECT`)**: `Alice works at Acme.` submitted twice -> Duplicate rejected, rejection event logged.

## 19. Retrieval and Graph Reasoning Examples

Given:
1. `Alice works at Acme.`
2. `Acme is headquartered in Tallinn.`

Query: `"Where is Alice's employer headquartered?"`
- Result: `"Tallinn (derived via multi-hop path: Alice [works_at] Acme -> Acme [headquartered_in] Tallinn)."`
- Returns **both** supporting claims with source provenance and bounded graph path.

## 20. Security Features

- Argon2id password hashing + constant-time verification + 5-failure lockout
- Server-enforced `role="user"` on signup (`extra="forbid"`), strict server-side `require_roles("admin")` on `/api/admin/*`
- Strict `owner_id` authorization checks on every claim, entity, conflict, graph, and history route (preventing IDOR/BOLA)
- Sliding-window rate limiting on `/api/auth/*` and `/api/memory/*` resistant to `X-Forwarded-For` spoofing
- SQLAlchemy 2.x parameterized ORM queries (no string-interpolated SQL)
- Prompt-injection pattern screening and `<UNTRUSTED_*>` data delimiter isolation
- Security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `CSP`, `Cache-Control: no-store`)

See [SECURITY_AUDIT.md](file:///D:/Antigravity_CLI_Projects/MemoryMesh/docs/SECURITY_AUDIT.md) for the complete 14-point audit.

## 21. Testing Instructions

```powershell
# Backend tests (19 tests)
backend\.venv\Scripts\python.exe -m pytest backend\tests -v

# Frontend tests (4 tests) and production build
cd frontend
npm.cmd run test
npm.cmd run build
```

## 22. Benchmark Methodology and Actual Results

Evaluated on a 220-case suite (`backend/benchmarks/dataset.py`) across 11 categories (100 ingestion/conflict cases + 120 retrieval/bitemporal/multi-hop/abstention/injection cases) using `LLM_PROVIDER=none` and an isolated SQLite database:

- **Conflict Classification Accuracy**: `1.0000` (100/100)
- **Retrieval Precision / Recall**: `1.0000` / `1.0000`
- **Temporal Accuracy**: `1.0000` (40/40)
- **Multi-Hop Accuracy**: `1.0000` (20/20)
- **Provenance Accuracy**: `1.0000` (60/60)
- **Abstention Accuracy**: `1.0000` (60/60)
- **Average Latency**: `9.783 ms` (`max: 49.13 ms`)
- **Total LLM Calls**: `0`
- **Peak Memory (`tracemalloc`)**: `1.61 MB`

See [TESTING_AND_BENCHMARKS.md](file:///D:/Antigravity_CLI_Projects/MemoryMesh/docs/TESTING_AND_BENCHMARKS.md) for full details and scope caveats.

## 23. Deployment Instructions

Prepared for **Render** (`render.yaml`, PostgreSQL **18** + Python FastAPI Web Service) and **Vercel** (`frontend/vercel.json`, Vite static SPA). See [DEPLOYMENT.md](file:///D:/Antigravity_CLI_Projects/MemoryMesh/docs/DEPLOYMENT.md).

## 24. Screenshots

- *Memory Studio (Extraction & Conflict Decisions)*: Placeholder (`docs/screenshots/memory-studio.png` — capture after starting local dev servers)
- *Conflict Intelligence (Side-by-Side Review)*: Placeholder (`docs/screenshots/conflict-intelligence.png`)
- *Interactive Memory Graph (React Flow)*: Placeholder (`docs/screenshots/memory-graph.png`)
- *Bitemporal & Provenance Explorers*: Placeholder (`docs/screenshots/temporal-explorer.png`)

## 25. Limitations

- With `LLM_PROVIDER=none`, natural-language extraction relies on deterministic linguistic templates; complex multi-clause prose outside supported patterns requires `structured_claims` or enabling `LLM_PROVIDER=openai`/`gemini`.
- Rate limiting is currently stored in-process in memory; multi-worker deployments should back the rate limiter with Redis.
- Live PostgreSQL 19 migration execution was blocked locally pending user-supplied `postgres` password in `.env`.

## 26. Future Improvements

- Redis-backed distributed rate limiting and token revocation list.
- Optional `pgvector` semantic fallback evaluated against lexical FTS benchmarks.
- Batch document ingestion & asynchronous background extraction queue.

## 27. Contributors

- Project Team / Hackathon Contributor(s) — *Add team member names and GitHub handles here.*
