# MemoryMesh API Documentation

Base URL (local): `http://localhost:8000`

All memory endpoints require `Authorization: Bearer <jwt_token>` and enforce strict `owner_id` isolation.

## Health & Authentication

- `GET /api/health`: Executes `SELECT 1` against the configured database and returns service health.
- `POST /api/auth/register`: Creates a standard `role="user"` account (`extra="forbid"` rejects client-supplied roles). Rate-limited.
- `POST /api/auth/login`: Authenticates by email or username, enforces rate limiting and 5-failure lockout, returns JWT access token.
- `GET /api/auth/me`: Returns authenticated user profile.

## Memory Operations

- `POST /api/memory/add`: Ingests natural-language or `structured_claims` payload, runs entity resolution, conflict classification (`ADD`/`UPDATE`/`SUPERSEDE`/`COEXIST`/`REJECT`/`FLAG`), provenance recording, and graph edge creation.
- `POST /api/memory/query`: Queries across valid time (`as_of_valid`), transaction time (`as_of_transaction`), context (`context_filter`), and bounded graph depth (`max_depth`). Returns grounded answer, supporting claims with provenance, graph paths, or explicit `abstained=true`.
- `GET /api/memory/claims`: Paginated list (`limit`, `offset`) filterable by `status`, `as_of_valid`, `as_of_transaction`, `include_historical`.
- `GET /api/memory/entities`: Paginated list of user-owned canonical entities and aliases.
- `GET /api/memory/{id}`: Returns a single claim with full provenance (404 if not owned by caller).
- `GET /api/memory/entity/{id}`: Returns entity details and all associated claims (404 if not owned by caller).
- `GET /api/memory/conflicts`: Paginated conflict list (`limit`, `offset`, `resolution_status`).
- `GET /api/memory/history/{id}`: Returns chronological `memory_events` for a claim.
- `POST /api/memory/resolve/{id}`: Resolves a conflict (`keep_a`, `keep_b`, `coexist`, `supersede_with_b`, `dismiss`) with mandatory audit reason.
- `GET /api/memory/graph/{id}`: Returns bounded NetworkX subgraph (`depth` 1..5) and supporting claims.
- `GET /api/memory/metrics`: Returns real-time database metrics for System Overview.

## Admin Endpoints (Server-Side `admin` Role Required)

- `GET /api/admin/users`: Lists accounts (`403` for non-admin).
- `PATCH /api/admin/users/{user_id}/role`: Updates user role (`403` for non-admin).
- `GET /api/admin/audit-logs`: Paginated audit log viewer (`403` for non-admin).
