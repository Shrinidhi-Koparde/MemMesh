"""Memory ingestion, retrieval, conflict intelligence, temporal, provenance, and graph APIs."""

from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.models import (
    AuditLog,
    Claim,
    Conflict,
    Entity,
    EntityAlias,
    MemoryEvent,
    OperationMetric,
    Source,
    User,
)
from app.schemas import (
    ClaimOut,
    ConflictOut,
    EntityDetailResponse,
    EntityOut,
    GraphResponse,
    MemoryAddRequest,
    MemoryAddResponse,
    MemoryEventOut,
    MemoryQueryRequest,
    MemoryQueryResponse,
    PaginatedClaimsResponse,
    PaginatedConflictsResponse,
    PaginatedEntitiesResponse,
    ResolveConflictRequest,
    SystemMetricsOut,
)
from app.services.ingestion import build_claim_out, ingest_memory
from app.services.retrieval import get_entity_subgraph, query_memory
from app.services.temporal import matches_bitemporal_slice, parse_temporal_value

router = APIRouter(prefix="/api/memory", tags=["Memory"])


def _load_claim_out(db: Session, claim: Claim) -> ClaimOut:
    subject = db.get(Entity, claim.subject_id)
    source = db.get(Source, claim.source_id)
    assert subject is not None
    return build_claim_out(claim, subject, source)


@router.post("/add", response_model=MemoryAddResponse, status_code=status.HTTP_201_CREATED)
def add_memory(
    payload: MemoryAddRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemoryAddResponse:
    """Ingest natural-language or structured memories through the conflict-aware bitemporal pipeline."""
    settings = get_settings()
    enforce_rate_limit(request, scope="api_memory_add", limit=settings.api_rate_limit_per_minute)
    return ingest_memory(db=db, owner_id=current_user.user_id, payload=payload)


@router.post("/query", response_model=MemoryQueryResponse)
def query_memories(
    payload: MemoryQueryRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemoryQueryResponse:
    """Run bitemporal, context-filtered, graph-backed retrieval and evidence-grounded answering."""
    settings = get_settings()
    enforce_rate_limit(request, scope="api_memory_query", limit=settings.api_rate_limit_per_minute)
    return query_memory(db=db, owner_id=current_user.user_id, payload=payload)


@router.get("/claims", response_model=PaginatedClaimsResponse)
def list_claims(
    status_filter: str | None = Query(default=None, alias="status"),
    as_of_valid: str | None = Query(default=None),
    as_of_transaction: str | None = Query(default=None),
    include_historical: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedClaimsResponse:
    """List owner-isolated claims with optional bitemporal and status filtering."""
    valid_dt, valid_err = parse_temporal_value(as_of_valid)
    tx_dt, tx_err = parse_temporal_value(as_of_transaction)
    if valid_err or tx_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=valid_err or tx_err)

    stmt = select(Claim).where(Claim.owner_id == current_user.user_id).order_by(Claim.created_at.desc())
    if status_filter:
        stmt = stmt.where(Claim.status == status_filter)

    all_matching = [
        c for c in db.scalars(stmt).all()
        if (valid_dt is None and tx_dt is None)
        or matches_bitemporal_slice(c, as_of_valid=valid_dt, as_of_transaction=tx_dt, include_historical=include_historical)
    ]

    total = len(all_matching)
    page = all_matching[offset : offset + limit]
    return PaginatedClaimsResponse(
        items=[_load_claim_out(db, c) for c in page],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/entities", response_model=PaginatedEntitiesResponse)
def list_entities(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedEntitiesResponse:
    """List entities belonging to the authenticated user."""
    total = db.scalar(
        select(func.count()).select_from(Entity).where(Entity.owner_id == current_user.user_id)
    ) or 0
    entities = db.scalars(
        select(Entity)
        .where(Entity.owner_id == current_user.user_id)
        .order_by(Entity.canonical_name.asc())
        .offset(offset)
        .limit(limit)
    ).all()

    items: list[EntityOut] = []
    for ent in entities:
        aliases = list(
            db.scalars(
                select(EntityAlias.alias_name).where(
                    EntityAlias.owner_id == current_user.user_id,
                    EntityAlias.entity_id == ent.entity_id,
                )
            ).all()
        )
        items.append(
            EntityOut(
                entity_id=ent.entity_id,
                canonical_name=ent.canonical_name,
                normalized_name=ent.normalized_name,
                entity_type=ent.entity_type,
                aliases=aliases,
                created_at=ent.created_at,
                updated_at=ent.updated_at,
            )
        )
    return PaginatedEntitiesResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/conflicts", response_model=PaginatedConflictsResponse)
def list_conflicts(
    resolution_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedConflictsResponse:
    """List detected conflicts for the authenticated user."""
    base_stmt = select(Conflict).where(Conflict.owner_id == current_user.user_id)
    count_stmt = select(func.count()).select_from(Conflict).where(Conflict.owner_id == current_user.user_id)
    if resolution_status:
        base_stmt = base_stmt.where(Conflict.resolution_status == resolution_status)
        count_stmt = count_stmt.where(Conflict.resolution_status == resolution_status)

    total = db.scalar(count_stmt) or 0
    conflicts = db.scalars(
        base_stmt.order_by(Conflict.created_at.desc()).offset(offset).limit(limit)
    ).all()

    items: list[ConflictOut] = []
    for cf in conflicts:
        claim_a = db.get(Claim, cf.claim_a)
        claim_b = db.get(Claim, cf.claim_b)
        if claim_a is None or claim_b is None:
            continue
        items.append(
            ConflictOut(
                conflict_id=cf.conflict_id,
                conflict_type=cf.conflict_type,
                resolution_status=cf.resolution_status,
                resolution_reason=cf.resolution_reason,
                created_at=cf.created_at,
                resolved_at=cf.resolved_at,
                claim_a=_load_claim_out(db, claim_a),
                claim_b=_load_claim_out(db, claim_b),
            )
        )
    return PaginatedConflictsResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/metrics", response_model=SystemMetricsOut)
def get_system_metrics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SystemMetricsOut:
    """Compute real-time operational metrics from PostgreSQL for the authenticated user."""
    uid = current_user.user_id
    total_entities = db.scalar(select(func.count()).select_from(Entity).where(Entity.owner_id == uid)) or 0
    total_claims = db.scalar(select(func.count()).select_from(Claim).where(Claim.owner_id == uid)) or 0
    current_claims = db.scalar(
        select(func.count()).select_from(Claim).where(Claim.owner_id == uid, Claim.status == "active")
    ) or 0
    historical_claims = db.scalar(
        select(func.count()).select_from(Claim).where(
            Claim.owner_id == uid, Claim.status.in_(["superseded", "historical"])
        )
    ) or 0
    flagged_claims = db.scalar(
        select(func.count()).select_from(Claim).where(Claim.owner_id == uid, Claim.status == "flagged")
    ) or 0
    conflicts_detected = db.scalar(select(func.count()).select_from(Conflict).where(Conflict.owner_id == uid)) or 0
    unresolved_conflicts = db.scalar(
        select(func.count()).select_from(Conflict).where(
            Conflict.owner_id == uid, Conflict.resolution_status == "unresolved"
        )
    ) or 0
    successful_retrievals = db.scalar(
        select(func.count()).select_from(OperationMetric).where(
            OperationMetric.owner_id == uid,
            OperationMetric.operation_type == "query",
            OperationMetric.success.is_(True),
        )
    ) or 0
    avg_latency = db.scalar(
        select(func.avg(OperationMetric.latency_ms)).where(OperationMetric.owner_id == uid)
    )

    return SystemMetricsOut(
        total_entities=total_entities,
        total_claims=total_claims,
        current_claims=current_claims,
        historical_claims=historical_claims,
        flagged_claims=flagged_claims,
        conflicts_detected=conflicts_detected,
        unresolved_conflicts=unresolved_conflicts,
        successful_retrievals=successful_retrievals,
        avg_processing_latency_ms=round(float(avg_latency or 0.0), 2),
    )


@router.get("/entity/{entity_id}", response_model=EntityDetailResponse)
def get_entity_detail(
    entity_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EntityDetailResponse:
    """Return an owner-verified entity and all its claims."""
    entity = db.get(Entity, entity_id)
    if entity is None or entity.owner_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found.")

    aliases = list(
        db.scalars(
            select(EntityAlias.alias_name).where(
                EntityAlias.owner_id == current_user.user_id,
                EntityAlias.entity_id == entity.entity_id,
            )
        ).all()
    )
    claims = db.scalars(
        select(Claim)
        .where(Claim.owner_id == current_user.user_id, Claim.subject_id == entity.entity_id)
        .order_by(Claim.created_at.desc())
    ).all()

    return EntityDetailResponse(
        entity=EntityOut(
            entity_id=entity.entity_id,
            canonical_name=entity.canonical_name,
            normalized_name=entity.normalized_name,
            entity_type=entity.entity_type,
            aliases=aliases,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
        ),
        claims=[_load_claim_out(db, c) for c in claims],
    )


@router.get("/history/{claim_id}", response_model=list[MemoryEventOut])
def get_claim_history(
    claim_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MemoryEventOut]:
    """Return the immutable state-transition event log for an owner-verified claim."""
    claim = db.get(Claim, claim_id)
    if claim is None or claim.owner_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found.")

    events = db.scalars(
        select(MemoryEvent)
        .where(MemoryEvent.owner_id == current_user.user_id, MemoryEvent.claim_id == claim_id)
        .order_by(MemoryEvent.timestamp.asc())
    ).all()
    return [
        MemoryEventOut(
            event_id=ev.event_id,
            claim_id=ev.claim_id,
            event_type=ev.event_type,
            previous_state=ev.previous_state,
            new_state=ev.new_state,
            reason=ev.reason,
            timestamp=ev.timestamp,
        )
        for ev in events
    ]


@router.post("/resolve/{conflict_id}", response_model=ConflictOut)
def resolve_conflict(
    conflict_id: uuid.UUID,
    payload: ResolveConflictRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConflictOut:
    """Authorized conflict resolution updating claim states and preserving auditability."""
    conflict = db.get(Conflict, conflict_id)
    if conflict is None or conflict.owner_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conflict not found.")

    claim_a = db.get(Claim, conflict.claim_a)
    claim_b = db.get(Claim, conflict.claim_b)
    if claim_a is None or claim_b is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Associated claims not found.")

    now = datetime.now(timezone.utc)
    if payload.resolution == "keep_a":
        claim_a.status = "active"
        claim_a.verification_status = "verified"
        claim_b.status = "rejected"
        claim_b.verification_status = "rejected"
        claim_b.invalidated_at = now
        conflict.resolution_status = "resolved_keep_a"
    elif payload.resolution == "keep_b":
        claim_a.status = "superseded"
        claim_a.invalidated_at = now
        claim_b.status = "active"
        claim_b.verification_status = "verified"
        conflict.resolution_status = "resolved_keep_b"
    elif payload.resolution == "supersede_with_b":
        claim_a.status = "superseded"
        claim_a.invalidated_at = now
        claim_b.status = "active"
        claim_b.decision = "SUPERSEDE"
        claim_b.supersedes_claim_id = claim_a.claim_id
        claim_b.verification_status = "verified"
        conflict.resolution_status = "superseded"
    elif payload.resolution == "coexist":
        claim_a.status = "active"
        claim_a.verification_status = "verified"
        claim_b.status = "active"
        claim_b.decision = "COEXIST"
        claim_b.verification_status = "verified"
        conflict.resolution_status = "resolved_coexist"
    elif payload.resolution == "dismiss":
        claim_b.status = "rejected"
        claim_b.invalidated_at = now
        conflict.resolution_status = "dismissed"

    conflict.resolution_reason = payload.reason
    conflict.resolved_by = current_user.user_id
    conflict.resolved_at = now

    for c in (claim_a, claim_b):
        db.add(
            MemoryEvent(
                owner_id=current_user.user_id,
                claim_id=c.claim_id,
                event_type="RESOLVED",
                previous_state=None,
                new_state={"status": c.status, "verification_status": c.verification_status, "resolution": payload.resolution},
                reason=payload.reason,
                timestamp=now,
            )
        )

    db.add(
        AuditLog(
            actor_id=current_user.user_id,
            action="conflict.resolve",
            resource_type="conflict",
            resource_id=str(conflict.conflict_id),
            audit_metadata={"resolution": payload.resolution, "reason": payload.reason},
            created_at=now,
        )
    )
    db.commit()
    db.refresh(conflict)

    return ConflictOut(
        conflict_id=conflict.conflict_id,
        conflict_type=conflict.conflict_type,
        resolution_status=conflict.resolution_status,
        resolution_reason=conflict.resolution_reason,
        created_at=conflict.created_at,
        resolved_at=conflict.resolved_at,
        claim_a=_load_claim_out(db, claim_a),
        claim_b=_load_claim_out(db, claim_b),
    )


@router.get("/graph/{entity_id}", response_model=GraphResponse)
def get_memory_graph(
    entity_id: uuid.UUID,
    depth: int = Query(default=2, ge=1, le=5),
    include_historical: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GraphResponse:
    """Return a bounded, cycle-free graph neighborhood rooted at `entity_id`."""
    graph_resp = get_entity_subgraph(
        db=db,
        owner_id=current_user.user_id,
        root_entity_id=entity_id,
        depth=depth,
        include_historical=include_historical,
    )
    if graph_resp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found.")
    return graph_resp


@router.get("/{claim_id}", response_model=ClaimOut)
def get_claim(
    claim_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ClaimOut:
    """Fetch a single claim with full provenance if owned by the authenticated user."""
    claim = db.get(Claim, claim_id)
    if claim is None or claim.owner_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found.")
    return _load_claim_out(db, claim)
