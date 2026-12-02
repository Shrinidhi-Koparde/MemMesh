# MemoryMesh Database Schema

All tables use UUID primary keys, explicit foreign keys with `CASCADE`/`RESTRICT` semantics, parameterized SQLAlchemy 2.x queries, and Alembic migrations (`backend/alembic/versions/0001_initial_schema.py`).

## Tables

1. **`users`**: `user_id` (PK), `email` (unique), `username` (unique), `password_hash` (Argon2id), `role` (`user|reviewer|admin`, check constraint), `is_active`, `failed_login_attempts`, `locked_until`, `created_at`, `updated_at`.
2. **`entities`**: `entity_id` (PK), `owner_id` (FK -> `users`, CASCADE), `canonical_name`, `normalized_name`, `entity_type`, `created_at`, `updated_at`. Unique `(owner_id, normalized_name, entity_type)`.
3. **`entity_aliases`**: `alias_id` (PK), `owner_id` (FK -> `users`, CASCADE), `entity_id` (FK -> `entities`, CASCADE), `alias_name`, `normalized_alias`, `created_at`. Unique `(owner_id, entity_id, normalized_alias)`.
4. **`sources`**: `source_id` (PK), `owner_id` (FK -> `users`, CASCADE), `source_type`, `source_reference`, `original_content`, `source_reliability` (`0.0..1.0`), `created_at`.
5. **`claims`**: `claim_id` (PK), `owner_id` (FK -> `users`, CASCADE), `subject_id` (FK -> `entities`, CASCADE), `predicate`, `object_value`, `normalized_object`, `object_entity_id` (FK -> `entities`, SET NULL), `context` (`JSONB` on PostgreSQL / `JSON` on SQLite), `context_key`, `valid_from`, `valid_to`, `recorded_at`, `invalidated_at`, `extraction_confidence`, `confidence`, `verification_status`, `status` (`active|superseded|historical|flagged|rejected`), `decision` (`ADD|UPDATE|SUPERSEDE|COEXIST|REJECT|FLAG`), `decision_reason`, `source_id` (FK -> `sources`, RESTRICT), `supersedes_claim_id` (FK -> `claims`, SET NULL), `search_text`, `created_at`. On PostgreSQL, a GIN index `ix_claims_search_fts` indexes `to_tsvector('english', search_text)`.
6. **`conflicts`**: `conflict_id` (PK), `owner_id` (FK -> `users`, CASCADE), `claim_a` (FK -> `claims`, CASCADE), `claim_b` (FK -> `claims`, CASCADE), `conflict_type`, `resolution_status`, `resolution_reason`, `resolved_by` (FK -> `users`, SET NULL), `created_at`, `resolved_at`.
7. **`memory_relationships`**: `relationship_id` (PK), `owner_id` (FK -> `users`, CASCADE), `source_entity` (FK -> `entities`, CASCADE), `target_entity` (FK -> `entities`, CASCADE), `relationship_type`, `claim_id` (FK -> `claims`, CASCADE), `created_at`.
8. **`memory_events`**: `event_id` (PK), `owner_id` (FK -> `users`, CASCADE), `claim_id` (FK -> `claims`, CASCADE), `event_type`, `previous_state`, `new_state`, `reason`, `timestamp`.
9. **`audit_logs`**: `log_id` (PK), `actor_id` (FK -> `users`, SET NULL), `action`, `resource_type`, `resource_id`, `metadata`, `created_at`.
10. **`operation_metrics`**: `metric_id` (PK), `owner_id` (FK -> `users`, CASCADE), `operation_type`, `success`, `latency_ms`, `llm_calls`, `created_at`.

## Bitemporal Semantics

- **Valid Time (`[valid_from, valid_to)`)**: Real-world interval when the claim held true.
- **Transaction Time (`[recorded_at, invalidated_at)`)**: Internal interval when MemoryMesh knew and considered the claim current prior to supersession or invalidation.
