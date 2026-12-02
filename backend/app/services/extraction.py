"""Hybrid deterministic-first structured fact extraction with strict validation."""

from dataclasses import dataclass, field
from datetime import datetime
import re

from app.services.llm_client import LLMClient, detect_prompt_injection
from app.services.predicate_norm import normalize_predicate
from app.services.temporal import extract_explicit_date_from_text, parse_temporal_value


@dataclass
class ExtractedClaimCandidate:
    subject: str
    predicate: str
    object_value: str
    subject_type: str = "unknown"
    object_type: str | None = None
    context: dict[str, str] = field(default_factory=dict)
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    is_transition: bool = False
    is_correction: bool = False
    extraction_confidence: float = 0.9
    needs_clarification: bool = False
    clarification_reason: str | None = None


@dataclass
class ExtractionResult:
    candidates: list[ExtractedClaimCandidate]
    needs_clarification: bool = False
    clarification_reason: str | None = None
    llm_calls: int = 0
    injection_flagged: bool = False


ENVIRONMENT_PATTERN = re.compile(
    r"\b(?:in|for)\s+(production|prod|staging|stage|development|dev|qa|testing|test)\b",
    re.IGNORECASE,
)
ENV_CANONICAL = {
    "prod": "production",
    "production": "production",
    "stage": "staging",
    "staging": "staging",
    "dev": "development",
    "development": "development",
    "qa": "qa",
    "test": "testing",
    "testing": "testing",
}

SAME_PERIOD_PATTERN = re.compile(r"\b(during the same period|same period|at the same time|currently)\b", re.IGNORECASE)
TRANSITION_VERBS = re.compile(
    r"\b(migrated to|upgraded to|moved to|switched to|transitioned to|replaced with|updated to)\b",
    re.IGNORECASE,
)
CORRECTION_PREFIX = re.compile(r"^\s*(?:correction|update|fix)\s*:\s*", re.IGNORECASE)


def _extract_context_from_text(text: str, base_context: dict[str, str] | None = None) -> tuple[dict[str, str], str]:
    """Extract environment/context qualifiers and return (context_dict, cleaned_text)."""
    ctx = {str(k).strip().lower(): str(v).strip().lower() for k, v in (base_context or {}).items()}
    cleaned = text

    for match in ENVIRONMENT_PATTERN.finditer(text):
        raw_env = match.group(1).lower()
        ctx.setdefault("environment", ENV_CANONICAL.get(raw_env, raw_env))
        cleaned = cleaned.replace(match.group(0), " ")

    # Remove trailing temporal phrases cleanly after parsing them elsewhere
    cleaned = SAME_PERIOD_PATTERN.sub(" ", cleaned)
    cleaned = re.sub(
        r"\b(recently|sometime last\s+\w+|a while ago|last week|last month)\b",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:on|since|from|starting|effective|as of)\s+"
        r"(?:\d{4}-\d{2}-\d{2}(?:[T\s]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)?|"
        r"(?:january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|"
        r"september|sep|sept|october|oct|november|nov|december|dec)\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?)\b",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,;")
    return ctx, cleaned


def _split_sentences(text: str) -> list[str]:
    """Split multi-sentence input without breaking decimal numbers like Python 3.12."""
    parts = re.split(r"(?<!\d)\.(?!\d)\s+|;\s+|\n+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _extract_single_sentence_deterministic(
    sentence: str,
    base_context: dict[str, str] | None = None,
    explicit_valid_from: datetime | None = None,
    explicit_valid_to: datetime | None = None,
) -> tuple[ExtractedClaimCandidate | None, str | None]:
    """Parse one factual sentence deterministically using linguistic patterns."""
    is_correction = bool(CORRECTION_PREFIX.match(sentence))
    working = CORRECTION_PREFIX.sub("", sentence).strip()
    is_transition = bool(TRANSITION_VERBS.search(working))

    parsed_date, date_issue = extract_explicit_date_from_text(working)
    valid_from = explicit_valid_from or parsed_date
    valid_to = explicit_valid_to

    ctx, core = _extract_context_from_text(working, base_context=base_context)

    # Pattern 1: "<Subject> migrated/upgraded to Python <ver>" or "<Subject> uses/runs Python <ver>"
    m_py = re.match(
        r"^(?P<subj>.+?)\s+(?:migrated\s+to|upgraded\s+to|switched\s+to|moved\s+to|uses|is\s+using|runs|is\s+running)\s+python\s+(?P<ver>[0-9]+(?:\.[0-9]+)*)$",
        core,
        re.IGNORECASE,
    )
    if m_py:
        subj = m_py.group("subj").strip()
        # Handle "Our production server" -> normalize subject if needed while preserving env context
        if subj.lower() in {"our production server", "production server", "the production server"}:
            subj = "Production Server"
        return ExtractedClaimCandidate(
            subject=subj,
            predicate="uses_python",
            object_value=m_py.group("ver").strip(),
            subject_type="system",
            context=ctx,
            valid_from=valid_from,
            valid_to=valid_to,
            is_transition=is_transition,
            is_correction=is_correction,
            extraction_confidence=0.95,
            needs_clarification=date_issue is not None and valid_from is None,
            clarification_reason=date_issue,
        ), date_issue

    # Pattern 2: "<Subject> works at / employed by / joined <Org>"
    m_work = re.match(
        r"^(?P<subj>.+?)\s+(?:works\s+at|is\s+employed\s+by|is\s+employed\s+at|joined|moved\s+to)\s+(?P<obj>.+)$",
        core,
        re.IGNORECASE,
    )
    if m_work:
        return ExtractedClaimCandidate(
            subject=m_work.group("subj").strip(),
            predicate="works_at",
            object_value=m_work.group("obj").strip(),
            subject_type="person",
            object_type="organization",
            context=ctx,
            valid_from=valid_from,
            valid_to=valid_to,
            is_transition=is_transition or ("joined" in core.lower()),
            is_correction=is_correction,
            extraction_confidence=0.94,
            needs_clarification=date_issue is not None and valid_from is None,
            clarification_reason=date_issue,
        ), date_issue

    # Pattern 3: "<Subject> [is] headquartered in / based in / located in / lives in <Location>"
    m_loc = re.match(
        r"^(?P<subj>.+?)\s+(?:is\s+)?(?P<pred>headquartered\s+in|based\s+in|located\s+in|lives\s+in|resides\s+in)\s+(?P<obj>.+)$",
        core,
        re.IGNORECASE,
    )
    if m_loc:
        return ExtractedClaimCandidate(
            subject=m_loc.group("subj").strip(),
            predicate=normalize_predicate(m_loc.group("pred")),
            object_value=m_loc.group("obj").strip(),
            object_type="location",
            context=ctx,
            valid_from=valid_from,
            valid_to=valid_to,
            is_transition=is_transition,
            is_correction=is_correction,
            extraction_confidence=0.93,
            needs_clarification=date_issue is not None and valid_from is None,
            clarification_reason=date_issue,
        ), date_issue

    # Pattern 4: Common relational & attribute verbs
    m_rel = re.match(
        r"^(?P<subj>.+?)\s+(?:is\s+)?(?P<pred>reports\s+to|managed\s+by|depends\s+on|hosted\s+on|deployed\s+on|runs\s+on|uses\s+database|has\s+database|owns|manages|uses|runs|supports|has\s+role|has\s+status|has\s+version|has\s+port|has\s+email)\s+(?P<obj>.+)$",
        core,
        re.IGNORECASE,
    )
    if m_rel:
        return ExtractedClaimCandidate(
            subject=m_rel.group("subj").strip(),
            predicate=normalize_predicate(m_rel.group("pred")),
            object_value=m_rel.group("obj").strip(),
            context=ctx,
            valid_from=valid_from,
            valid_to=valid_to,
            is_transition=is_transition,
            is_correction=is_correction,
            extraction_confidence=0.90,
            needs_clarification=date_issue is not None and valid_from is None,
            clarification_reason=date_issue,
        ), date_issue

    # Pattern 5: "<Subject>'s <attribute> is <value>"
    m_poss = re.match(
        r"^(?P<subj>.+?)'s\s+(?P<attr>[a-zA-Z0-9_\s]{2,40}?)\s+(?:is|was|changed\s+to|became)\s+(?P<obj>.+)$",
        core,
        re.IGNORECASE,
    )
    if m_poss:
        attr = m_poss.group("attr").strip()
        pred = normalize_predicate(f"has {attr}" if not attr.lower().startswith("has ") else attr)
        return ExtractedClaimCandidate(
            subject=m_poss.group("subj").strip(),
            predicate=pred,
            object_value=m_poss.group("obj").strip(),
            context=ctx,
            valid_from=valid_from,
            valid_to=valid_to,
            is_transition=is_transition or ("changed to" in core.lower()) or ("became" in core.lower()),
            is_correction=is_correction,
            extraction_confidence=0.88,
            needs_clarification=date_issue is not None and valid_from is None,
            clarification_reason=date_issue,
        ), date_issue

    # Pattern 6: "<Subject> is/was <Object>" (simple copula, short subject)
    m_cop = re.match(
        r"^(?P<subj>[A-Za-z0-9_.\-\s]{2,60}?)\s+(?:is|was|became)\s+(?P<obj>.+)$",
        core,
        re.IGNORECASE,
    )
    if m_cop:
        subj = m_cop.group("subj").strip()
        if len(subj.split()) <= 5:
            return ExtractedClaimCandidate(
                subject=subj,
                predicate="is",
                object_value=m_cop.group("obj").strip(),
                context=ctx,
                valid_from=valid_from,
                valid_to=valid_to,
                is_transition=is_transition or ("became" in core.lower()),
                is_correction=is_correction,
                extraction_confidence=0.80,
                needs_clarification=date_issue is not None and valid_from is None,
                clarification_reason=date_issue,
            ), date_issue

    return None, date_issue


def extract_claims_from_input(
    content: str,
    base_context: dict[str, str] | None = None,
    valid_from: str | datetime | None = None,
    valid_to: str | datetime | None = None,
) -> ExtractionResult:
    """Extract structured facts deterministically first, falling back to validated LLM if enabled."""
    vf, vf_err = parse_temporal_value(valid_from)
    vt, vt_err = parse_temporal_value(valid_to)
    if vf_err or vt_err:
        return ExtractionResult(
            candidates=[],
            needs_clarification=True,
            clarification_reason=vf_err or vt_err,
            llm_calls=0,
        )

    injection_flagged, inj_reason = detect_prompt_injection(content)
    if injection_flagged:
        return ExtractionResult(
            candidates=[],
            needs_clarification=True,
            clarification_reason=f"Input flagged for prompt-injection pattern and isolated: {inj_reason}",
            llm_calls=0,
            injection_flagged=True,
        )

    candidates: list[ExtractedClaimCandidate] = []
    clarification_reasons: list[str] = []
    unmatched_sentences: list[str] = []

    for sentence in _split_sentences(content):
        cand, date_issue = _extract_single_sentence_deterministic(
            sentence,
            base_context=base_context,
            explicit_valid_from=vf,
            explicit_valid_to=vt,
        )
        if cand is not None:
            candidates.append(cand)
            if cand.needs_clarification and cand.clarification_reason:
                clarification_reasons.append(cand.clarification_reason)
        else:
            unmatched_sentences.append(sentence)
            if date_issue:
                clarification_reasons.append(date_issue)

    llm_calls = 0
    if unmatched_sentences:
        llm = LLMClient()
        if llm.is_enabled:
            llm_facts, calls = llm.extract_facts("\n".join(unmatched_sentences))
            llm_calls += calls
            if llm_facts:
                for lf in llm_facts:
                    lf_vf, lf_err = parse_temporal_value(lf.valid_from)
                    if lf_err:
                        clarification_reasons.append(lf_err)
                    ctx = {**(base_context or {}), **lf.context}
                    candidates.append(
                        ExtractedClaimCandidate(
                            subject=lf.subject.strip(),
                            predicate=normalize_predicate(lf.predicate),
                            object_value=lf.object.strip(),
                            subject_type=lf.subject_type,
                            context={str(k).lower(): str(v).lower() for k, v in ctx.items()},
                            valid_from=vf or lf_vf,
                            valid_to=vt,
                            is_transition=lf.is_transition,
                            extraction_confidence=lf.confidence,
                        )
                    )

    if not candidates:
        return ExtractionResult(
            candidates=[],
            needs_clarification=True,
            clarification_reason=(
                "; ".join(clarification_reasons)
                if clarification_reasons
                else "Could not confidently extract a structured fact. Provide an explicit statement or structured_claims."
            ),
            llm_calls=llm_calls,
        )

    return ExtractionResult(
        candidates=candidates,
        needs_clarification=bool(clarification_reasons),
        clarification_reason="; ".join(clarification_reasons) if clarification_reasons else None,
        llm_calls=llm_calls,
    )
