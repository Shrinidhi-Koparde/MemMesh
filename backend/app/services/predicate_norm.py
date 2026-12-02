"""Deterministic predicate normalization and semantic cardinality metadata."""

import re

# Maps varied linguistic predicates to canonical snake_case forms
PREDICATE_SYNONYMS: dict[str, str] = {
    "uses python": "uses_python",
    "runs python": "uses_python",
    "python version": "uses_python",
    "migrated to python": "uses_python",
    "upgraded to python": "uses_python",
    "uses": "uses",
    "runs": "runs",
    "runs on": "runs_on",
    "hosted on": "hosted_on",
    "deployed on": "deployed_on",
    "works at": "works_at",
    "employed by": "works_at",
    "employed at": "works_at",
    "joined": "works_at",
    "headquartered in": "headquartered_in",
    "hq in": "headquartered_in",
    "based in": "based_in",
    "located in": "located_in",
    "lives in": "lives_in",
    "resides in": "lives_in",
    "has role": "has_role",
    "role is": "has_role",
    "is role": "has_role",
    "title is": "has_role",
    "is": "is",
    "has status": "has_status",
    "status is": "has_status",
    "reports to": "reports_to",
    "managed by": "managed_by",
    "owns": "owns",
    "manages": "manages",
    "depends on": "depends_on",
    "has version": "has_version",
    "version": "has_version",
    "has email": "has_email",
    "email": "has_email",
    "has port": "has_port",
    "port": "has_port",
    "has database": "uses_database",
    "uses database": "uses_database",
}

# Predicates that are single-valued within a given (subject, context, overlapping time)
# unless distinct periods or contexts apply.
SINGLE_VALUED_PREDICATES: set[str] = {
    "uses_python",
    "has_version",
    "has_status",
    "has_role",
    "works_at",
    "headquartered_in",
    "based_in",
    "located_in",
    "lives_in",
    "reports_to",
    "hosted_on",
    "deployed_on",
    "runs_on",
    "has_email",
    "has_port",
    "uses_database",
    "is",
}

# Predicates that naturally allow multiple simultaneous objects even in the same context
MULTI_VALUED_PREDICATES: set[str] = {
    "depends_on",
    "owns",
    "manages",
    "knows",
    "uses",
    "collaborates_with",
    "member_of",
    "has_skill",
    "supports",
}

# Entity-linking predicates whose object typically represents another Entity in the graph
RELATIONAL_PREDICATES: set[str] = {
    "works_at",
    "headquartered_in",
    "based_in",
    "located_in",
    "lives_in",
    "reports_to",
    "managed_by",
    "owns",
    "manages",
    "depends_on",
    "hosted_on",
    "deployed_on",
    "runs_on",
    "collaborates_with",
    "member_of",
    "uses_database",
}


def normalize_predicate(raw_predicate: str) -> str:
    """Normalize a predicate string into canonical snake_case."""
    cleaned = re.sub(r"[^a-zA-Z0-9\s_]+", " ", raw_predicate.strip().lower())
    spaced = re.sub(r"[\s_]+", " ", cleaned).strip()
    if spaced in PREDICATE_SYNONYMS:
        return PREDICATE_SYNONYMS[spaced]
    snake = spaced.replace(" ", "_")
    return snake or "related_to"


def is_single_valued(predicate: str) -> bool:
    """Return True if two distinct objects for this predicate in the same context/time conflict."""
    if predicate in MULTI_VALUED_PREDICATES:
        return False
    return predicate in SINGLE_VALUED_PREDICATES or predicate.startswith("has_") or predicate.startswith("uses_")


def is_relational_predicate(predicate: str) -> bool:
    """Return True if the object should also be resolved as a graph target entity."""
    return predicate in RELATIONAL_PREDICATES
