# Testing & Benchmarks

## Automated Test Results

### Backend (`pytest`)
Command: `backend\.venv\Scripts\python.exe -m pytest backend\tests -v`
- **Total**: 19
- **Passed**: 19
- **Failed**: 0
- **Skipped**: 0

Test suites:
- `backend/tests/test_auth_and_security.py` (8 tests): DB connectivity + security headers, signup role protection, admin RBAC, cross-user IDOR isolation, login rate limiting + anti-enumeration + X-Forwarded-For spoof resistance, secret non-exposure, SQL injection protection, prompt injection resistance.
- `backend/tests/test_entity_and_ingestion.py` (2 tests): entity normalization/alias matching without false merges (`Server A` vs `Server B`), duplicate rejection & provenance separation.
- `backend/tests/test_conflicts_and_temporal.py` (6 tests): Case 1 `SUPERSEDE`, Case 2 `COEXIST`, Case 3 `FLAG` + resolution, ambiguous date non-invention, half-open boundary checks, bitemporal valid-time vs transaction-time queries.
- `backend/tests/test_retrieval_and_graph.py` (2 tests): 2-hop graph reasoning (`Alice -> works_at -> Acme -> headquartered_in -> Tallinn`) with both supporting claims, abstention on missing entities and unanswerable attributes.
- `backend/tests/test_integration_journeys.py` (1 test): end-to-end Python 3.10 -> 3.12 migration, current & historical queries, live metrics verification.

> Note: Backend automated tests ran against an isolated temporary SQLite database (`conftest.py`) because local PostgreSQL 19 requires a user-supplied `postgres` password not yet configured in `.env`.

### Frontend (`vitest` + `tsc` + `vite build`)
Commands: `npm.cmd run test` and `npm.cmd run build` (inside `frontend/`)
- **Total**: 4
- **Passed**: 4
- **Failed**: 0
- **Skipped**: 0
- Production build (`tsc -b && vite build`): succeeded (`dist/assets/index-BsEf68r1.js`, `255.77 kB` gzip).

## Benchmark Methodology & Actual Measured Results

Dataset: `backend/benchmarks/dataset.py` (220 cases across 11 categories, 20 cases per category):
1. New facts (`ADD`)
2. Duplicate facts (`REJECT`)
3. Superseded facts (`SUPERSEDE`)
4. Context-dependent facts (`COEXIST`)
5. Contradictory facts (`FLAG`)
6. Historical queries (`as_of_valid`)
7. Late-arriving bitemporal queries (`as_of_transaction`)
8. Multi-hop graph questions
9. Missing information (abstention)
10. Unanswerable attribute questions (abstention)
11. Prompt injection attempts (blocked/abstained)

Run command: `Push-Location backend; .venv\Scripts\python.exe -m benchmarks.run_benchmark; Pop-Location`

Actual measured results (`docs/benchmark_results.json`, `LLM_PROVIDER=none`, isolated SQLite DB):

| Metric | Measured Value | Target |
|--------|---------------|--------|
| Total Evaluation Cases | 220 (100 ingest/conflict + 120 query) | >= 200 |
| Conflict Classification Accuracy | 1.0000 (100/100) | >= 0.95 |
| Retrieval Precision | 1.0000 | >= 0.90 |
| Retrieval Recall | 1.0000 | >= 0.90 |
| Temporal Accuracy | 1.0000 (40/40) | >= 0.95 |
| Multi-Hop Accuracy | 1.0000 (20/20) | >= 0.90 |
| Provenance Accuracy | 1.0000 (60/60) | 1.0000 |
| Abstention Accuracy | 1.0000 (60/60) | >= 0.95 |
| Average Processing Latency | 9.783 ms | < 50 ms |
| Max Processing Latency | 49.130 ms | < 200 ms |
| Total LLM Calls | 0 | Minimal / 0 deterministic |
| Peak Python Memory (`tracemalloc`) | 1.61 MB | < 100 MB |
| Total Benchmark Runtime | 8.779 s | - |

> **Honesty Note**: During the initial benchmark run, `abstention_accuracy` measured `0.6667` because unanswerable attribute questions on known entities (e.g., `"Host-1's stock price in 2030"`) matched on entity anchor alone. Requiring attribute/predicate token overlap in `backend/app/services/retrieval.py` raised measured abstention accuracy and precision to `1.0000` on this evaluation suite. Because this suite uses deterministic linguistic templates, real-world noisy phrasing outside these templates will require enabling `LLM_PROVIDER=openai` or `gemini` and is not claimed to achieve 100% accuracy in the wild.
