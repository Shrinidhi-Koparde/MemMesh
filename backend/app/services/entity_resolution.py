"""Deterministic-first entity normalization and resolution engine."""

from dataclasses import dataclass
from difflib import SequenceMatcher
import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Entity, EntityAlias


COMMON_SUFFIXES = re.compile(r"\b(inc|corp|corporation|llc|ltd|co)\b\.?", re.IGNORECASE)


def normalize_entity_name(name: str) -> str:
    """Normalize entity text deterministically without collapsing distinct identifiers."""
    text = name.strip().lower()
    text = re.sub(r"\s+", " ", text)
    # Strip trailing punctuation but keep numbers/versions/letters (e.g. Server A vs Server B)
    text = re.sub(r"^[^\w]+|[^\w]+$", "", text)
    return text


def _strip_org_suffix(norm: str) -> str:
    stripped = COMMON_SUFFIXES.sub("", norm)
    return re.sub(r"\s+", " ", stripped).strip()


def _has_distinct_identifier_tokens(a: str, b: str) -> bool:
    """Prevent merging entities distinguished by trailing numbers/letters like 'Server A' vs 'Server B'."""
    tokens_a = a.split()
    tokens_b = b.split()
    if not tokens_a or not tokens_b:
        return False
    # If both share prefix but differ in short alphanumeric identifier token (A vs B, 1 vs 2)
    if len(tokens_a) == len(tokens_b) and tokens_a[:-1] == tokens_b[:-1] and tokens_a[-1] != tokens_b[-1]:
        return True
    nums_a = re.findall(r"\d+", a)
    nums_b = re.findall(r"\d+", b)
    if nums_a != nums_b:
        return True
    return False


@dataclass
class ResolutionOutcome:
    entity: Entity
    method: str
    confidence: float
    created_new: bool
    reason: str


def infer_entity_type(name: str, explicit_type: str | None = None) -> str:
    """Infer basic entity type deterministically if not explicitly provided."""
    if explicit_type and explicit_type.strip().lower() != "unknown":
        return explicit_type.strip().lower()
    lower = name.strip().lower()
    if any(tok in lower for tok in ("server", "node", "cluster", "db", "database", "service", "api", "host")):
        return "system"
    if any(tok in lower for tok in ("inc", "corp", "llc", "ltd", "labs", "company", "org")):
        return "organization"
    return "unknown"


def resolve_entity(
    db: Session,
    owner_id: uuid.UUID,
    raw_name: str,
    entity_type: str | None = None,
    fuzzy_threshold: float = 0.90,
) -> ResolutionOutcome:
    """Resolve an entity name using deterministic stages before controlled fuzzy matching.

    Stages:
    1. Exact canonical name (case-sensitive)
    2. Normalized name (case-insensitive, whitespace normalized)
    3. Alias match in entity_aliases
    4. Controlled fuzzy match (high threshold >= 0.90 + distinct identifier guard)
    5. Create new canonical entity
    """
    canonical_candidate = re.sub(r"\s+", " ", raw_name.strip())
    norm_name = normalize_entity_name(canonical_candidate)
    inferred_type = infer_entity_type(canonical_candidate, entity_type)

    owner_entities = db.scalars(
        select(Entity).where(Entity.owner_id == owner_id)
    ).all()

    # 1. Exact canonical name match
    for ent in owner_entities:
        if ent.canonical_name == canonical_candidate:
            return ResolutionOutcome(
                entity=ent,
                method="exact_canonical",
                confidence=1.0,
                created_new=False,
                reason=f"Matched existing entity '{ent.canonical_name}' by exact canonical name.",
            )

    # 2. Normalized name match
    for ent in owner_entities:
        if ent.normalized_name == norm_name:
            return ResolutionOutcome(
                entity=ent,
                method="normalized_name",
                confidence=0.98,
                created_new=False,
                reason=f"Matched existing entity '{ent.canonical_name}' by normalized name '{norm_name}'.",
            )

    # 3. Alias match
    alias_row = db.scalar(
        select(EntityAlias).where(
            EntityAlias.owner_id == owner_id,
            EntityAlias.normalized_alias == norm_name,
        )
    )
    if alias_row is not None:
        ent = db.get(Entity, alias_row.entity_id)
        if ent is not None and ent.owner_id == owner_id:
            return ResolutionOutcome(
                entity=ent,
                method="alias_match",
                confidence=0.95,
                created_new=False,
                reason=f"Matched existing entity '{ent.canonical_name}' via alias '{alias_row.alias_name}'.",
            )

    # 4. Controlled fuzzy matching (with strict identifier & type safety)
    stripped_cand = _strip_org_suffix(norm_name)
    best_ent: Entity | None = None
    best_ratio = 0.0
    for ent in owner_entities:
        if inferred_type != "unknown" and ent.entity_type != "unknown" and ent.entity_type != inferred_type:
            continue
        if _has_distinct_identifier_tokens(norm_name, ent.normalized_name):
            continue
        stripped_ent = _strip_org_suffix(ent.normalized_name)
        if stripped_cand and stripped_cand == stripped_ent and len(stripped_cand) >= 3:
            # e.g., "Acme Corp" vs "Acme"
            _ensure_alias(db, owner_id, ent.entity_id, canonical_candidate, norm_name)
            return ResolutionOutcome(
                entity=ent,
                method="normalized_org_suffix",
                confidence=0.93,
                created_new=False,
                reason=f"Matched '{canonical_candidate}' to '{ent.canonical_name}' after stripping organization suffix.",
            )
        ratio = SequenceMatcher(None, norm_name, ent.normalized_name).ratio()
        if ratio >= fuzzy_threshold and ratio > best_ratio:
            best_ratio = ratio
            best_ent = ent

    if best_ent is not None:
        _ensure_alias(db, owner_id, best_ent.entity_id, canonical_candidate, norm_name)
        return ResolutionOutcome(
            entity=best_ent,
            method="controlled_fuzzy",
            confidence=round(best_ratio, 3),
            created_new=False,
            reason=(
                f"Matched '{canonical_candidate}' to '{best_ent.canonical_name}' "
                f"via controlled fuzzy similarity ({best_ratio:.3f} >= {fuzzy_threshold})."
            ),
        )

    # 5. Create new canonical entity
    new_ent = Entity(
        owner_id=owner_id,
        canonical_name=canonical_candidate,
        normalized_name=norm_name,
        entity_type=inferred_type,
    )
    db.add(new_ent)
    db.flush()
    return ResolutionOutcome(
        entity=new_ent,
        method="created_new",
        confidence=1.0,
        created_new=True,
        reason=f"Created new entity '{canonical_candidate}' (type={inferred_type}).",
    )


def _ensure_alias(
    db: Session,
    owner_id: uuid.UUID,
    entity_id: uuid.UUID,
    alias_name: str,
    normalized_alias: str,
) -> None:
    existing = db.scalar(
        select(EntityAlias).where(
            EntityAlias.owner_id == owner_id,
            EntityAlias.entity_id == entity_id,
            EntityAlias.normalized_alias == normalized_alias,
        )
    )
    if existing is None:
        db.add(
            EntityAlias(
                owner_id=owner_id,
                entity_id=entity_id,
                alias_name=alias_name,
                normalized_alias=normalized_alias,
            )
        )
        db.flush()
