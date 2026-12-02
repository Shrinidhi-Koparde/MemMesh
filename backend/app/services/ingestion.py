"""Transactional 12-stage memory ingestion pipeline."""

from datetime import datetime, timezone
import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    Claim,
    Conflict,
    Entity,
    MemoryEvent,
    MemoryRelationship,
    OperationMetric,
    Source,
)
from app.schemas import (
    ClaimOut,
    EntityResolutionTrace,
    IngestionItemResult,
    MemoryAddRequest,
    MemoryAddResponse,
    ProvenanceOut,
)
from app.services.conflict_engine import (
    canonical_context_key,
    evaluate_claim_decision,
    normalize_object_value,
)
from app.services.entity_resolution import resolve_entity
from app.services.extraction import ExtractedClaimCandidate, extract_claims_from_input
from app.services.predicate_norm import is_relational_predicate, normalize_predicate
from app.services.temporal import ensure_utc, parse_temporal_value

DEFAULT_SOURCE_RELIABILITY: dict[str, float] = {
    "system": 0.95,
    "api": 0.90,
    "document": 0.85,
    "user": 0.78,
    "agent": 0.72,
    "chat": 0.70,
}


def compute_source_reliability(source_type: str, explicit_reliability: float | None) -> float:
    """Determine source reliability deterministically without conflating with extraction confidence."""
    if explicit_reliability is not None:
        return round(float(explicit_reliability), 3)
    return DEFAULT_SOURCE_RELIABILITY.get(source_type.lower(), 0.75)


def compute_combined_confidence(extraction_conf: float, source_reliability: float) -> float:
    """Rule-based combination of extraction confidence and source reliability."""
    return round(min(1.0, max(0.0, 0.5 * extraction_conf + 0.5 * source_reliability)), 3)


def build_claim_out(claim: Claim, subject: Entity, source: Source | None = None) -> ClaimOut:
    """Serialize a Claim ORM object with subject and provenance metadata."""
    prov = None
    if source is not None:
        prov = ProvenanceOut(
            source_id=source.source_id,
            source_type=source.source_type,
            source_reference=source.source_reference,
            original_content=source.original_content,
            source_reliability=source.source_reliability,
            extraction_confidence=claim.extraction_confidence,
            combined_confidence=claim.confidence,
            verification_status=claim.verification_status,
            created_at=source.created_at,
        )
    return ClaimOut(
        claim_id=claim.claim_id,
        subject_id=claim.subject_id,
        subject_name=subject.canonical_name,
        subject_type=subject.entity_type,
        predicate=claim.predicate,
        object_value=claim.object_value,
        object_entity_id=claim.object_entity_id,
        context=claim.context or {},
        valid_from=claim.valid_from,
        valid_to=claim.valid_to,
        recorded_at=claim.recorded_at,
        invalidated_at=claim.invalidated_at,
        extraction_confidence=claim.extraction_confidence,
        confidence=claim.confidence,
        verification_status=claim.verification_status,
        status=claim.status,
        decision=claim.decision,
        decision_reason=claim.decision_reason,
        supersedes_claim_id=claim.supersedes_claim_id,
        created_at=claim.created_at,
        provenance=prov,
    )


def ingest_memory(
    db: Session,
    owner_id: uuid.UUID,
    payload: MemoryAddRequest,
    recorded_at_override: datetime | None = None,
) -> MemoryAddResponse:
    """Execute the full validation -> extraction -> resolution -> conflict -> bitemporal transaction pipeline."""
    start_time = time.perf_counter()
    now = ensure_utc(recorded_at_override) or datetime.now(timezone.utc)
    reliability = compute_source_reliability(payload.source_type, payload.source_reliability)

    source = Source(
        owner_id=owner_id,
        source_type=payload.source_type,
        source_reference=payload.source_reference,
        original_content=payload.content,
        source_reliability=reliability,
        created_at=now,
    )
    db.add(source)
    db.flush()

    llm_calls = 0
    needs_clarification = False
    clarification_reason: str | None = None
    candidates: list[ExtractedClaimCandidate] = []

    if payload.structured_claims:
        for sc in payload.structured_claims:
            vf, vf_err = parse_temporal_value(sc.valid_from if sc.valid_from is not None else payload.valid_from)
            vt, vt_err = parse_temporal_value(sc.valid_to if sc.valid_to is not None else payload.valid_to)
            if vf_err or vt_err:
                needs_clarification = True
                clarification_reason = vf_err or vt_err
                continue
            merged_ctx = {**payload.context, **sc.context}
            candidates.append(
                ExtractedClaimCandidate(
                    subject=sc.subject.strip(),
                    predicate=normalize_predicate(sc.predicate),
                    object_value=sc.object.strip(),
                    subject_type=sc.subject_type,
                    object_type=sc.object_type,
                    context={str(k).strip().lower(): str(v).strip().lower() for k, v in merged_ctx.items()},
                    valid_from=vf,
                    valid_to=vt,
                    is_transition=False,
                    extraction_confidence=sc.confidence,
                )
            )
    else:
        ext = extract_claims_from_input(
            content=payload.content,
            base_context=payload.context,
            valid_from=payload.valid_from,
            valid_to=payload.valid_to,
        )
        llm_calls += ext.llm_calls
        candidates = ext.candidates
        needs_clarification = ext.needs_clarification
        clarification_reason = ext.clarification_reason

    results: list[IngestionItemResult] = []

    for cand in candidates:
        subject_res = resolve_entity(
            db=db,
            owner_id=owner_id,
            raw_name=cand.subject,
            entity_type=cand.subject_type,
        )
        subject_entity = subject_res.entity

        object_entity: Entity | None = None
        if is_relational_predicate(cand.predicate):
            obj_res = resolve_entity(
                db=db,
                owner_id=owner_id,
                raw_name=cand.object_value,
                entity_type=cand.object_type or "unknown",
            )
            object_entity = obj_res.entity

        ctx_key = canonical_context_key(cand.context)
        norm_obj = normalize_object_value(cand.object_value)

        existing_claims = list(
            db.scalars(
                select(Claim).where(
                    Claim.owner_id == owner_id,
                    Claim.subject_id == subject_entity.entity_id,
                    Claim.predicate == cand.predicate,
                )
            ).all()
        )

        outcome = evaluate_claim_decision(
            existing_claims=existing_claims,
            normalized_object=norm_obj,
            context_key=ctx_key,
            valid_from=cand.valid_from,
            valid_to=cand.valid_to,
            predicate=cand.predicate,
            is_transition=cand.is_transition,
            is_correction=cand.is_correction,
        )

        res_trace = EntityResolutionTrace(
            input_name=cand.subject,
            resolved_entity_id=subject_entity.entity_id,
            canonical_name=subject_entity.canonical_name,
            entity_type=subject_entity.entity_type,
            method=subject_res.method,
            confidence=subject_res.confidence,
            created_new=subject_res.created_new,
            reason=subject_res.reason,
        )

        if outcome.decision == "REJECT":
            assert outcome.target_claim is not None
            db.add(
                MemoryEvent(
                    owner_id=owner_id,
                    claim_id=outcome.target_claim.claim_id,
                    event_type="REJECTED",
                    previous_state={"status": outcome.target_claim.status},
                    new_state={"status": outcome.target_claim.status, "duplicate_source_id": str(source.source_id)},
                    reason=outcome.reason,
                    timestamp=now,
                )
            )
            results.append(
                IngestionItemResult(
                    claim=build_claim_out(outcome.target_claim, subject_entity, source),
                    decision="REJECT",
                    reason=outcome.reason,
                    affected_claim_id=outcome.target_claim.claim_id,
                    entity_resolution=res_trace,
                )
            )
            continue

        combined_conf = compute_combined_confidence(cand.extraction_confidence, reliability)
        claim_status = "flagged" if outcome.decision == "FLAG" else "active"
        search_text = " ".join(
            [
                subject_entity.canonical_name,
                cand.predicate.replace("_", " "),
                cand.object_value,
                " ".join(f"{k} {v}" for k, v in cand.context.items()),
            ]
        ).strip()

        new_claim = Claim(
            owner_id=owner_id,
            subject_id=subject_entity.entity_id,
            predicate=cand.predicate,
            object_value=cand.object_value,
            normalized_object=norm_obj,
            object_entity_id=object_entity.entity_id if object_entity else None,
            context=cand.context,
            context_key=ctx_key,
            valid_from=cand.valid_from,
            valid_to=cand.valid_to,
            recorded_at=now,
            invalidated_at=None,
            extraction_confidence=cand.extraction_confidence,
            confidence=combined_conf,
            verification_status="disputed" if outcome.decision == "FLAG" else "unverified",
            status=claim_status,
            decision=outcome.decision,
            decision_reason=outcome.reason,
            source_id=source.source_id,
            supersedes_claim_id=outcome.target_claim.claim_id if outcome.decision in ("SUPERSEDE", "UPDATE") and outcome.target_claim else None,
            search_text=search_text,
            created_at=now,
        )
        db.add(new_claim)
        db.flush()

        conflict_id: uuid.UUID | None = None
        affected_id: uuid.UUID | None = outcome.target_claim.claim_id if outcome.target_claim else None

        if outcome.decision == "SUPERSEDE" and outcome.target_claim is not None:
            target = outcome.target_claim
            prev_state = {
                "status": target.status,
                "valid_to": target.valid_to.isoformat() if target.valid_to else None,
                "invalidated_at": target.invalidated_at.isoformat() if target.invalidated_at else None,
            }
            target.status = "superseded"
            target.invalidated_at = now
            if outcome.close_target_valid_to is not None and (
                target.valid_to is None or ensure_utc(target.valid_to) > outcome.close_target_valid_to
            ):
                target.valid_to = outcome.close_target_valid_to

            db.add(
                MemoryEvent(
                    owner_id=owner_id,
                    claim_id=target.claim_id,
                    event_type="SUPERSEDED",
                    previous_state=prev_state,
                    new_state={
                        "status": target.status,
                        "valid_to": target.valid_to.isoformat() if target.valid_to else None,
                        "invalidated_at": now.isoformat(),
                        "superseded_by": str(new_claim.claim_id),
                    },
                    reason=outcome.reason,
                    timestamp=now,
                )
            )
            conflict = Conflict(
                owner_id=owner_id,
                claim_a=target.claim_id,
                claim_b=new_claim.claim_id,
                conflict_type="supersession_candidate",
                resolution_status="superseded",
                resolution_reason=outcome.reason,
                created_at=now,
                resolved_at=now,
            )
            db.add(conflict)
            db.flush()
            conflict_id = conflict.conflict_id

        elif outcome.decision == "UPDATE" and outcome.target_claim is not None:
            target = outcome.target_claim
            prev_state = {"status": target.status, "object_value": target.object_value}
            target.status = "historical"
            target.invalidated_at = now
            db.add(
                MemoryEvent(
                    owner_id=owner_id,
                    claim_id=target.claim_id,
                    event_type="UPDATED",
                    previous_state=prev_state,
                    new_state={"status": "historical", "updated_by": str(new_claim.claim_id)},
                    reason=outcome.reason,
                    timestamp=now,
                )
            )

        elif outcome.decision == "FLAG" and outcome.target_claim is not None:
            conflict = Conflict(
                owner_id=owner_id,
                claim_a=outcome.target_claim.claim_id,
                claim_b=new_claim.claim_id,
                conflict_type=outcome.conflict_type or "direct_contradiction",
                resolution_status="unresolved",
                resolution_reason=outcome.reason,
                created_at=now,
            )
            db.add(conflict)
            db.flush()
            conflict_id = conflict.conflict_id

        # Event for the newly created claim
        db.add(
            MemoryEvent(
                owner_id=owner_id,
                claim_id=new_claim.claim_id,
                event_type="FLAGGED" if outcome.decision == "FLAG" else ("COEXISTED" if outcome.decision == "COEXIST" else "CREATED"),
                previous_state=None,
                new_state={
                    "status": new_claim.status,
                    "decision": new_claim.decision,
                    "object_value": new_claim.object_value,
                    "context": new_claim.context,
                },
                reason=outcome.reason,
                timestamp=now,
            )
        )

        # Graph edge creation when relational predicate targets another entity
        if object_entity is not None:
            db.add(
                MemoryRelationship(
                    owner_id=owner_id,
                    source_entity=subject_entity.entity_id,
                    target_entity=object_entity.entity_id,
                    relationship_type=cand.predicate,
                    claim_id=new_claim.claim_id,
                    created_at=now,
                )
            )

        results.append(
            IngestionItemResult(
                claim=build_claim_out(new_claim, subject_entity, source),
                decision=outcome.decision,  # type: ignore[arg-type]
                reason=outcome.reason,
                conflict_id=conflict_id,
                affected_claim_id=affected_id,
                entity_resolution=res_trace,
            )
        )

    elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
    db.add(
        AuditLog(
            actor_id=owner_id,
            action="memory.ingest",
            resource_type="source",
            resource_id=str(source.source_id),
            audit_metadata={"results_count": len(results), "needs_clarification": needs_clarification},
            created_at=now,
        )
    )
    db.add(
        OperationMetric(
            owner_id=owner_id,
            operation_type="ingest",
            success=not needs_clarification or len(results) > 0,
            latency_ms=elapsed_ms,
            llm_calls=llm_calls,
            created_at=now,
        )
    )
    db.commit()

    return MemoryAddResponse(
        source_id=source.source_id,
        results=results,
        needs_clarification=needs_clarification,
        clarification_reason=clarification_reason,
        processing_ms=elapsed_ms,
        llm_calls=llm_calls,
    )
