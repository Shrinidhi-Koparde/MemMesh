"""Deterministic conflict classification and explainable decision engine."""

from dataclasses import dataclass
from datetime import datetime
import json
import re

from app.models import Claim
from app.services.predicate_norm import is_single_valued
from app.services.temporal import ensure_utc, intervals_overlap


def canonical_context_key(context: dict | None) -> str:
    """Create a deterministic canonical JSON key for context equality checks."""
    if not context:
        return "{}"
    normalized = {str(k).strip().lower(): str(v).strip().lower() for k, v in context.items() if str(v).strip()}
    return json.dumps(normalized, sort_keys=True, separators=(",", ":"))


def normalize_object_value(value: str) -> str:
    """Normalize an object literal for deterministic duplicate and equality checks."""
    return re.sub(r"\s+", " ", value.strip().lower())


@dataclass
class DecisionOutcome:
    decision: str  # ADD | UPDATE | SUPERSEDE | COEXIST | REJECT | FLAG
    reason: str
    conflict_type: str | None = None
    target_claim: Claim | None = None
    close_target_valid_to: datetime | None = None


def evaluate_claim_decision(
    existing_claims: list[Claim],
    normalized_object: str,
    context_key: str,
    valid_from: datetime | None,
    valid_to: datetime | None,
    predicate: str,
    is_transition: bool,
    is_correction: bool,
) -> DecisionOutcome:
    """Classify an incoming claim against existing claims for the same (subject, predicate).

    Never uses naive 'latest statement wins'.
    """
    candidates = [c for c in existing_claims if c.status != "rejected"]
    if not candidates:
        return DecisionOutcome(
            decision="ADD",
            reason="No competing or prior claims exist for this subject and predicate.",
        )

    # 1. Duplicate check across existing non-superseded claims (or identical historical interval)
    for existing in candidates:
        if existing.normalized_object == normalized_object and existing.context_key == context_key:
            if existing.status == "active" and intervals_overlap(existing.valid_from, existing.valid_to, valid_from, valid_to):
                return DecisionOutcome(
                    decision="REJECT",
                    reason=(
                        f"Duplicate claim rejected: '{existing.object_value}' already exists "
                        f"in the same context ({context_key}) and overlapping validity period."
                    ),
                    conflict_type="duplicate",
                    target_claim=existing,
                )

    # Filter active/flagged claims that share the exact same context
    same_context_active = [
        c for c in candidates
        if c.status in ("active", "flagged") and c.context_key == context_key
    ]

    # 2. Different context -> COEXIST
    if not same_context_active:
        different_ctx = [c for c in candidates if c.status == "active" and c.context_key != context_key]
        if different_ctx:
            return DecisionOutcome(
                decision="COEXIST",
                reason=(
                    f"Claim applies to context {context_key}, which differs from existing "
                    f"active context {different_ctx[0].context_key}; both remain valid."
                ),
            )
        # Only historical/superseded claims existed before
        if is_transition:
            return DecisionOutcome(
                decision="ADD",
                reason="Added new fact following previously superseded history.",
            )
        return DecisionOutcome(
            decision="COEXIST",
            reason="Claim applies to a distinct time period from prior historical records.",
        )

    # Multi-valued predicates allow multiple distinct active objects in the same context
    if not is_single_valued(predicate):
        return DecisionOutcome(
            decision="COEXIST",
            reason=f"Predicate '{predicate}' supports multiple concurrent values; coexisting with existing claims.",
        )

    # 3. Evaluate overlapping same-context claims with different object values
    overlapping_conflicts = [
        c for c in same_context_active
        if c.normalized_object != normalized_object
        and intervals_overlap(c.valid_from, c.valid_to, valid_from, valid_to)
    ]

    if not overlapping_conflicts:
        # Non-overlapping time intervals in same context -> COEXIST
        return DecisionOutcome(
            decision="COEXIST",
            reason=(
                "Validity interval does not overlap existing same-context claims; "
                "both historical/temporal periods coexist."
            ),
        )

    target = overlapping_conflicts[0]

    # 4. Explicit correction -> UPDATE (preserves previous state in memory_events)
    if is_correction:
        return DecisionOutcome(
            decision="UPDATE",
            reason=(
                f"Explicit correction updates prior value '{target.object_value}' to "
                f"'{normalized_object}' in context {context_key} while preserving event history."
            ),
            conflict_type="correction_update",
            target_claim=target,
        )

    # 5. Explicit state transition / migration OR strictly later explicit valid_from -> SUPERSEDE
    target_vf = ensure_utc(target.valid_from)
    incoming_vf = ensure_utc(valid_from)
    strictly_later_dated = (
        incoming_vf is not None
        and (target_vf is None or incoming_vf > target_vf)
        and is_transition
    )
    if is_transition or strictly_later_dated:
        if target_vf is not None and incoming_vf is not None and incoming_vf < target_vf:
            # Late-arriving past transition that predates an already-active newer claim -> FLAG
            return DecisionOutcome(
                decision="FLAG",
                reason=(
                    f"Incoming claim effective {incoming_vf.date()} predates active claim "
                    f"'{target.object_value}' (effective {target_vf.date()}); flagged for review."
                ),
                conflict_type="temporal_overlap",
                target_claim=target,
            )
        return DecisionOutcome(
            decision="SUPERSEDE",
            reason=(
                f"Confirmed transition supersedes prior value '{target.object_value}' in context {context_key}; "
                f"historical claim is preserved."
            ),
            conflict_type="supersession_candidate",
            target_claim=target,
            close_target_valid_to=incoming_vf,
        )

    # 6. Same context, overlapping time, conflicting value, NO transition/supersession evidence -> FLAG
    return DecisionOutcome(
        decision="FLAG",
        reason=(
            f"Unresolved contradiction in context {context_key}: incoming value '{normalized_object}' "
            f"conflicts with active claim '{target.object_value}' over an overlapping validity period."
        ),
        conflict_type="direct_contradiction",
        target_claim=target,
    )
