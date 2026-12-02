"""Bitemporal interval validation, overlap logic, and historical query filters."""

from datetime import datetime, timezone
import re

from app.models import Claim


MONTH_NAMES = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}


def ensure_utc(dt: datetime | None) -> datetime | None:
    """Normalize a datetime to timezone-aware UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_temporal_value(
    value: str | datetime | None,
    reference_now: datetime | None = None,
) -> tuple[datetime | None, str | None]:
    """Parse an explicit date/datetime string safely using deterministic rules.

    Returns (parsed_utc_datetime, ambiguity_or_error_reason).
    If a date string is ambiguous (e.g. 'recently', 'last week', '01/02/03'),
    does NOT silently invent a date; returns (None, reason).
    """
    if value is None:
        return None, None
    if isinstance(value, datetime):
        return ensure_utc(value), None

    raw = value.strip()
    if not raw:
        return None, None

    lower = raw.lower()
    vague_terms = (
        "recently", "soon", "sometime", "later", "earlier", "ago",
        "last week", "next week", "last month", "next month", "yesterday", "today", "tomorrow",
    )
    if any(term == lower or f" {term} " in f" {lower} " for term in vague_terms):
        return None, f"Ambiguous relative temporal expression '{raw}' cannot be resolved without an explicit date."

    # ISO date / datetime (YYYY-MM-DD...)
    if re.match(r"^\d{4}-\d{2}-\d{2}", raw):
        try:
            normalized = raw.replace("Z", "+00:00").replace(" ", "T")
            dt = datetime.fromisoformat(normalized)
            return ensure_utc(dt), None
        except ValueError as exc:
            return None, f"Invalid ISO date '{raw}': {exc}"

    # Month + Day (+ optional Year) like "February 15" or "February 15, 2026"
    m = re.match(
        r"^(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|sept|october|oct|november|nov|december|dec)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?$",
        lower,
    )
    if m:
        month = MONTH_NAMES[m.group(1)]
        day = int(m.group(2))
        if m.group(3):
            year = int(m.group(3))
        else:
            ref = ensure_utc(reference_now) or datetime.now(timezone.utc)
            year = ref.year
        try:
            return datetime(year, month, day, tzinfo=timezone.utc), None
        except ValueError as exc:
            return None, f"Invalid calendar date '{raw}': {exc}"

    # Reject slash-separated ambiguous dates like 03/04/2026
    if re.match(r"^\d{1,2}/\d{1,2}/\d{2,4}$", raw):
        return None, f"Ambiguous numeric date format '{raw}'. Use ISO format YYYY-MM-DD."

    return None, f"Unrecognized or ambiguous date '{raw}'. Use ISO YYYY-MM-DD or 'Month Day, Year'."


def extract_explicit_date_from_text(
    text: str,
    reference_now: datetime | None = None,
) -> tuple[datetime | None, str | None]:
    """Extract an explicit date expression or detect vague temporal ambiguity in text."""
    iso_match = re.search(
        r"\b(\d{4}-\d{2}-\d{2}(?:[T\s]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)?)\b",
        text,
    )
    if iso_match:
        return parse_temporal_value(iso_match.group(1), reference_now=reference_now)

    month_pattern = (
        r"\b(?:on|since|from|starting|effective|as of|in)\s+"
        r"((?:january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|"
        r"september|sep|sept|october|oct|november|nov|december|dec)\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?)\b"
    )
    m = re.search(month_pattern, text, re.IGNORECASE)
    if m:
        return parse_temporal_value(m.group(1), reference_now=reference_now)

    m2 = re.search(
        r"\b((?:january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|"
        r"september|sep|sept|october|oct|november|nov|december|dec)\s+\d{1,2}(?:st|nd|rd|th)?,\s+\d{4})\b",
        text,
        re.IGNORECASE,
    )
    if m2:
        return parse_temporal_value(m2.group(1), reference_now=reference_now)

    # Check for ambiguous slash dates
    slash_match = re.search(r"\b(\d{1,2}/\d{1,2}/\d{2,4})\b", text)
    if slash_match:
        return None, f"Ambiguous numeric date '{slash_match.group(1)}' detected; please specify YYYY-MM-DD."

    # Check for vague relative terms when expressing a change/migration
    if re.search(r"\b(recently|sometime last|a while ago|last week|last month)\b", text, re.IGNORECASE):
        return None, "Ambiguous temporal phrase detected (e.g. 'recently' / 'last week'); no date invented."

    return None, None


def intervals_overlap(
    start_a: datetime | None,
    end_a: datetime | None,
    start_b: datetime | None,
    end_b: datetime | None,
) -> bool:
    """Determine if two half-open [start, end) validity intervals overlap.

    Boundary rule: if A ends at T (end_a == T) and B starts at T (start_b == T),
    they do NOT overlap.
    """
    sa = ensure_utc(start_a)
    ea = ensure_utc(end_a)
    sb = ensure_utc(start_b)
    eb = ensure_utc(end_b)

    if ea is not None and sb is not None and ea <= sb:
        return False
    if eb is not None and sa is not None and eb <= sa:
        return False
    return True


def is_valid_at_time(claim: Claim, valid_at: datetime) -> bool:
    """Check whether a claim was true in the real world at `valid_at` ([valid_from, valid_to))."""
    target = ensure_utc(valid_at)
    assert target is not None
    vf = ensure_utc(claim.valid_from)
    vt = ensure_utc(claim.valid_to)
    if vf is not None and target < vf:
        return False
    if vt is not None and target >= vt:
        return False
    return True


def was_known_at_time(claim: Claim, tx_at: datetime) -> bool:
    """Check whether MemoryMesh knew the claim at transaction time `tx_at` ([recorded_at, invalidated_at))."""
    target = ensure_utc(tx_at)
    assert target is not None
    rec = ensure_utc(claim.recorded_at)
    inv = ensure_utc(claim.invalidated_at)
    if rec is not None and target < rec:
        return False
    if inv is not None and target >= inv:
        return False
    return True


def matches_bitemporal_slice(
    claim: Claim,
    as_of_valid: datetime | None = None,
    as_of_transaction: datetime | None = None,
    include_historical: bool = False,
) -> bool:
    """Evaluate a claim against bitemporal valid-time and transaction-time constraints."""
    if claim.status == "rejected":
        return False

    if as_of_transaction is not None:
        if not was_known_at_time(claim, as_of_transaction):
            return False
    else:
        if not include_historical and as_of_valid is None and claim.status in ("superseded", "historical"):
            return False

    if as_of_valid is not None:
        return is_valid_at_time(claim, as_of_valid)

    if not include_historical and as_of_transaction is None:
        now = datetime.now(timezone.utc)
        vf = ensure_utc(claim.valid_from)
        vt = ensure_utc(claim.valid_to)
        if vt is not None and now >= vt:
            return False
        if vf is not None and vf > now:
            return False

    return True
