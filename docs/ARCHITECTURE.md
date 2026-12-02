# MemoryMesh Architecture

MemoryMesh replaces naive `STORE -> RETRIEVE -> GENERATE` pipelines with a deterministic-first, conflict-aware, bitemporal reasoning architecture:

```
INPUT
  |
  v
VALIDATION (Pydantic v2 + Prompt-Injection Screening)
  |
  v
STRUCTURED EXTRACTION (Deterministic Rules + Optional Validated LLM)
  |
  v
ENTITY RESOLUTION (Exact -> Normalized -> Alias -> Guarded Fuzzy -> Create)
  |
  v
PREDICATE NORMALIZATION (Canonical Snake Case + Cardinality Metadata)
  |
  v
COMPETING CLAIM RETRIEVAL (Owner + Subject + Predicate)
  |
  v
CONFLICT CLASSIFICATION & TEMPORAL REASONING (ADD / UPDATE / SUPERSEDE / COEXIST / REJECT / FLAG)
  |
  v
PROVENANCE RECORDING & TRANSACTIONAL COMMIT (Claims + Conflicts + Events + Relationships + AuditLog)
```

## Retrieval & Multi-Hop Graph Pipeline

1. **Query Screening**: Prompt-injection detection rejects instruction-override attempts before processing.
2. **Temporal & Context Parsing**: Separates `as_of_valid` (real-world truth) from `as_of_transaction` (when MemoryMesh learned a fact) and infers context filters (`production`, `staging`, etc.).
3. **Entity Anchoring**: Matches query tokens against canonical entity names and aliases scoped to `owner_id`.
4. **Bitemporal Filtering & Lexical Scoring**: Evaluates half-open `[valid_from, valid_to)` and `[recorded_at, invalidated_at)` intervals and requires predicate/object attribute overlap.
5. **Bounded NetworkX Traversal**: Builds an owner-scoped `MultiDiGraph` filtered to the bitemporal slice and runs cycle-prevented BFS bounded by `GRAPH_MAX_DEPTH`, `GRAPH_MAX_SEEDS`, and `GRAPH_MAX_NODES`.
6. **Evidence-Backed Synthesis or Abstention**: Returns explicit abstention when supporting evidence is missing or ungrounded.

## Computational Efficiency

- **0 local neural models** (no LSTM, CNN, GAN, GNN, or local transformers).
- **0 LLM calls by default** (`LLM_PROVIDER=none`); optional external LLM calls are restricted strictly to unstructured fallback extraction and grounded answer phrasing.
- Deterministic algorithms handle entity normalization, duplicate detection, conflict classification, temporal intervals, confidence decomposition, graph traversal, and database consistency.
