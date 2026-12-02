"""Pydantic v2 request and response schemas for MemoryMesh."""

from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


ALLOWED_SOURCE_TYPES = {"user", "document", "api", "system", "agent", "chat"}


class RegisterRequest(BaseModel):
    """Registration payload. Role cannot be supplied by clients."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    email: str
    username: str
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class RoleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "reviewer", "admin"]


class StructuredClaimInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(min_length=1, max_length=255)
    predicate: str = Field(min_length=1, max_length=128)
    object: str = Field(min_length=1, max_length=1000)
    subject_type: str = Field(default="unknown", max_length=64)
    object_type: str | None = Field(default=None, max_length=64)
    context: dict[str, str] = Field(default_factory=dict)
    valid_from: str | datetime | None = None
    valid_to: str | datetime | None = None
    confidence: float = Field(default=0.88, ge=0.0, le=1.0)


class MemoryAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=8000)
    source_type: str = Field(default="user", max_length=64)
    source_reference: str | None = Field(default=None, max_length=512)
    source_reliability: float | None = Field(default=None, ge=0.0, le=1.0)
    context: dict[str, str] = Field(default_factory=dict)
    valid_from: str | datetime | None = None
    valid_to: str | datetime | None = None
    structured_claims: list[StructuredClaimInput] | None = None

    @field_validator("source_type")
    @classmethod
    def validate_source_type(cls, v: str) -> str:
        val = v.strip().lower()
        if val not in ALLOWED_SOURCE_TYPES:
            raise ValueError(f"source_type must be one of {sorted(ALLOWED_SOURCE_TYPES)}")
        return val


class ProvenanceOut(BaseModel):
    source_id: uuid.UUID
    source_type: str
    source_reference: str | None
    original_content: str
    source_reliability: float
    extraction_confidence: float
    combined_confidence: float
    verification_status: str
    created_at: datetime


class EntityResolutionTrace(BaseModel):
    input_name: str
    resolved_entity_id: uuid.UUID
    canonical_name: str
    entity_type: str
    method: str
    confidence: float
    created_new: bool
    reason: str


class ClaimOut(BaseModel):
    claim_id: uuid.UUID
    subject_id: uuid.UUID
    subject_name: str
    subject_type: str
    predicate: str
    object_value: str
    object_entity_id: uuid.UUID | None
    context: dict[str, Any]
    valid_from: datetime | None
    valid_to: datetime | None
    recorded_at: datetime
    invalidated_at: datetime | None
    extraction_confidence: float
    confidence: float
    verification_status: str
    status: str
    decision: str
    decision_reason: str
    supersedes_claim_id: uuid.UUID | None
    created_at: datetime
    provenance: ProvenanceOut | None = None


class IngestionItemResult(BaseModel):
    claim: ClaimOut | None
    decision: Literal["ADD", "UPDATE", "SUPERSEDE", "COEXIST", "REJECT", "FLAG"]
    reason: str
    conflict_id: uuid.UUID | None = None
    affected_claim_id: uuid.UUID | None = None
    entity_resolution: EntityResolutionTrace | None = None


class MemoryAddResponse(BaseModel):
    source_id: uuid.UUID
    results: list[IngestionItemResult]
    needs_clarification: bool = False
    clarification_reason: str | None = None
    processing_ms: float
    llm_calls: int = 0


class MemoryQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=2000)
    as_of_valid: str | datetime | None = None
    as_of_transaction: str | datetime | None = None
    context_filter: dict[str, str] | None = None
    max_depth: int = Field(default=3, ge=1, le=5)
    max_seeds: int = Field(default=10, ge=1, le=25)
    include_historical: bool = False


class GraphPathStep(BaseModel):
    source_entity: str
    predicate: str
    target_entity: str
    claim_id: uuid.UUID
    valid_from: datetime | None
    valid_to: datetime | None
    status: str


class MemoryQueryResponse(BaseModel):
    question: str
    intent: str
    answer: str
    abstained: bool
    abstention_reason: str | None = None
    confidence: float
    supporting_claims: list[ClaimOut]
    graph_paths: list[list[GraphPathStep]]
    as_of_valid: datetime | None = None
    as_of_transaction: datetime | None = None
    latency_ms: float
    llm_calls: int = 0


class ConflictOut(BaseModel):
    conflict_id: uuid.UUID
    conflict_type: str
    resolution_status: str
    resolution_reason: str
    created_at: datetime
    resolved_at: datetime | None
    claim_a: ClaimOut
    claim_b: ClaimOut


class ResolveConflictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolution: Literal["keep_a", "keep_b", "coexist", "supersede_with_b", "dismiss"]
    reason: str = Field(min_length=3, max_length=1000)


class MemoryEventOut(BaseModel):
    event_id: uuid.UUID
    claim_id: uuid.UUID
    event_type: str
    previous_state: dict[str, Any] | None
    new_state: dict[str, Any]
    reason: str
    timestamp: datetime


class EntityOut(BaseModel):
    entity_id: uuid.UUID
    canonical_name: str
    normalized_name: str
    entity_type: str
    aliases: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class EntityDetailResponse(BaseModel):
    entity: EntityOut
    claims: list[ClaimOut]


class GraphNodeOut(BaseModel):
    id: str
    label: str
    entity_type: str
    is_seed: bool = False


class GraphEdgeOut(BaseModel):
    id: str
    source: str
    target: str
    label: str
    claim_id: str
    status: str
    valid_from: datetime | None = None
    valid_to: datetime | None = None


class GraphResponse(BaseModel):
    root_entity_id: uuid.UUID
    depth: int
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    supporting_claims: list[ClaimOut]


class SystemMetricsOut(BaseModel):
    total_entities: int
    total_claims: int
    current_claims: int
    historical_claims: int
    flagged_claims: int
    conflicts_detected: int
    unresolved_conflicts: int
    successful_retrievals: int
    avg_processing_latency_ms: float


class PaginatedClaimsResponse(BaseModel):
    items: list[ClaimOut]
    total: int
    limit: int
    offset: int


class PaginatedConflictsResponse(BaseModel):
    items: list[ConflictOut]
    total: int
    limit: int
    offset: int


class PaginatedEntitiesResponse(BaseModel):
    items: list[EntityOut]
    total: int
    limit: int
    offset: int
