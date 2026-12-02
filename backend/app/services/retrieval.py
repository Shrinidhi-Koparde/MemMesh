"""Lexical, bitemporal, context-aware, and bounded NetworkX graph retrieval engine."""

from collections import deque
from datetime import datetime, timezone
import re
import time
import uuid

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Claim, Entity, EntityAlias, MemoryRelationship, OperationMetric, Source
from app.schemas import (
    ClaimOut,
    GraphEdgeOut,
    GraphNodeOut,
    GraphPathStep,
    GraphResponse,
    MemoryQueryRequest,
    MemoryQueryResponse,
)
from app.services.entity_resolution import normalize_entity_name
from app.services.extraction import ENV_CANONICAL
from app.services.ingestion import build_claim_out
from app.services.llm_client import LLMClient, detect_prompt_injection
from app.services.temporal import extract_explicit_date_from_text, matches_bitemporal_slice, parse_temporal_value

STOPWORDS = {
    "what", "where", "who", "when", "which", "how", "is", "was", "are", "were",
    "the", "a", "an", "in", "on", "at", "of", "for", "to", "from", "did", "does",
    "do", "know", "known", "knew", "true", "memorymesh", "about", "currently",
    "present", "previously", "before", "after", "with", "by",
}


def _tokenize(text: str) -> list[str]:
    cleaned = re.sub(r"'s\b", "", text.lower())
    tokens = re.findall(r"[a-z0-9_.+-]+", cleaned)
    return [t for t in tokens if t not in STOPWORDS and len(t) >= 2]


def _classify_query(question: str, as_of_valid: datetime | None, as_of_transaction: datetime | None) -> str:
    lower = question.lower()
    if as_of_transaction is not None or re.search(r"\b(know|knew|known)\s+on\b", lower):
        return "bitemporal_transaction"
    if as_of_valid is not None or any(w in lower for w in ("was ", "were ", "previously", "historically", "before ", "on ")):
        return "historical_valid_time"
    if "'s " in lower or "employer" in lower or "headquartered" in lower or "reports to" in lower:
        return "multi_hop_graph"
    return "factual_lookup"


def _infer_context_filter(question: str, explicit_filter: dict[str, str] | None) -> dict[str, str]:
    if explicit_filter:
        return {str(k).lower(): str(v).lower() for k, v in explicit_filter.items()}
    ctx: dict[str, str] = {}
    for raw, canon in ENV_CANONICAL.items():
        if re.search(rf"\b{re.escape(raw)}\b", question.lower()):
            ctx["environment"] = canon
            break
    return ctx


def _infer_temporal_slices(
    question: str,
    req_valid: str | datetime | None,
    req_tx: str | datetime | None,
) -> tuple[datetime | None, datetime | None]:
    as_of_valid, _ = parse_temporal_value(req_valid)
    as_of_tx, _ = parse_temporal_value(req_tx)

    if as_of_valid is None and as_of_tx is None:
        extracted_dt, _ = extract_explicit_date_from_text(question)
        if extracted_dt is not None:
            if re.search(r"\b(know|knew|known|recorded)\b", question, re.IGNORECASE):
                as_of_tx = extracted_dt
            else:
                as_of_valid = extracted_dt
    return as_of_valid, as_of_tx


def _anchor_entities(db: Session, owner_id: uuid.UUID, question: str, max_seeds: int) -> list[Entity]:
    """Identify seed entities mentioned in the question using canonical names and aliases."""
    q_norm = normalize_entity_name(question)
    q_tokens = set(_tokenize(question))

    entities = list(db.scalars(select(Entity).where(Entity.owner_id == owner_id)).all())
    aliases = list(db.scalars(select(EntityAlias).where(EntityAlias.owner_id == owner_id)).all())
    alias_by_entity: dict[uuid.UUID, list[str]] = {}
    for al in aliases:
        alias_by_entity.setdefault(al.entity_id, []).append(al.normalized_alias)

    scored: list[tuple[float, Entity]] = []
    for ent in entities:
        score = 0.0
        names_to_check = [ent.normalized_name] + alias_by_entity.get(ent.entity_id, [])
        for name in names_to_check:
            if not name:
                continue
            if re.search(rf"\b{re.escape(name)}\b", q_norm):
                score = max(score, 10.0 + len(name) * 0.1)
            else:
                ent_tokens = set(_tokenize(name))
                if ent_tokens and ent_tokens.issubset(q_tokens):
                    score = max(score, 6.0 + len(ent_tokens))
                elif ent_tokens & q_tokens:
                    overlap = len(ent_tokens & q_tokens) / len(ent_tokens)
                    if overlap >= 0.5:
                        score = max(score, 3.0 * overlap)
        if score > 0:
            scored.append((score, ent))

    scored.sort(key=lambda item: (-item[0], item[1].canonical_name))
    return [ent for _, ent in scored[:max_seeds]]


def _build_scoped_graph(
    db: Session,
    owner_id: uuid.UUID,
    as_of_valid: datetime | None,
    as_of_transaction: datetime | None,
    include_historical: bool,
) -> tuple[nx.MultiDiGraph, dict[uuid.UUID, Entity], dict[uuid.UUID, Claim]]:
    """Build an owner-isolated NetworkX graph filtered by bitemporal rules."""
    entities = {
        e.entity_id: e
        for e in db.scalars(select(Entity).where(Entity.owner_id == owner_id)).all()
    }
    claims = {
        c.claim_id: c
        for c in db.scalars(select(Claim).where(Claim.owner_id == owner_id)).all()
    }
    rels = list(
        db.scalars(select(MemoryRelationship).where(MemoryRelationship.owner_id == owner_id)).all()
    )

    graph = nx.MultiDiGraph()
    for eid, ent in entities.items():
        graph.add_node(str(eid), label=ent.canonical_name, entity_type=ent.entity_type)

    for rel in rels:
        claim = claims.get(rel.claim_id)
        if claim is None:
            continue
        if not matches_bitemporal_slice(
            claim,
            as_of_valid=as_of_valid,
            as_of_transaction=as_of_transaction,
            include_historical=include_historical,
        ):
            continue
        graph.add_edge(
            str(rel.source_entity),
            str(rel.target_entity),
            key=str(rel.claim_id),
            predicate=rel.relationship_type,
            claim_id=str(rel.claim_id),
            status=claim.status,
            confidence=claim.confidence,
        )

    return graph, entities, claims


def _bounded_bfs_paths(
    graph: nx.MultiDiGraph,
    seed_ids: list[uuid.UUID],
    max_depth: int,
    max_nodes: int,
) -> list[list[tuple[str, str, str, str]]]:
    """Traverse bounded multi-hop paths from seed nodes with cycle prevention."""
    paths: list[list[tuple[str, str, str, str]]] = []
    visited_nodes: set[str] = set()

    for seed in seed_ids:
        seed_str = str(seed)
        if seed_str not in graph:
            continue
        queue: deque[tuple[str, list[tuple[str, str, str, str]], set[str]]] = deque()
        queue.append((seed_str, [], {seed_str}))
        visited_nodes.add(seed_str)

        while queue and len(visited_nodes) <= max_nodes:
            current_node, current_path, path_nodes = queue.popleft()
            if current_path:
                paths.append(current_path)
            if len(current_path) >= max_depth:
                continue

            # Deterministic ordering of neighbors
            neighbors = sorted(graph.out_edges(current_node, keys=True, data=True), key=lambda x: (x[1], x[2]))
            for u, v, _k, data in neighbors:
                if v in path_nodes:
                    continue  # Cycle prevention
                visited_nodes.add(v)
                if len(visited_nodes) > max_nodes:
                    break
                step = (u, data["predicate"], v, data["claim_id"])
                queue.append((v, current_path + [step], path_nodes | {v}))

    return paths


def _score_claim(
    claim: Claim,
    subject: Entity,
    q_tokens: set[str],
    context_filter: dict[str, str],
) -> float:
    """Compute deterministic lexical + context + confidence relevance score."""
    score = 0.0
    haystack_tokens = set(_tokenize(f"{subject.canonical_name} {claim.predicate} {claim.object_value} {claim.search_text}"))
    overlap = q_tokens & haystack_tokens
    if overlap:
        score += len(overlap) * 2.5

    subj_tokens = set(_tokenize(subject.canonical_name))
    if subj_tokens and subj_tokens.issubset(q_tokens):
        score += 4.0

    pred_tokens = set(_tokenize(claim.predicate.replace("_", " ")))
    if pred_tokens & q_tokens:
        score += 2.5

    if context_filter:
        claim_ctx = {str(k).lower(): str(v).lower() for k, v in (claim.context or {}).items()}
        if all(claim_ctx.get(k) == v for k, v in context_filter.items()):
            score += 3.0
        elif any(k in claim_ctx and claim_ctx[k] != v for k, v in context_filter.items()):
            score -= 5.0

    if claim.status == "active":
        score += 1.0
    elif claim.status == "flagged":
        score -= 0.5

    score += claim.confidence
    return score


def query_memory(
    db: Session,
    owner_id: uuid.UUID,
    payload: MemoryQueryRequest,
) -> MemoryQueryResponse:
    """Retrieve bitemporal, context-filtered, graph-backed evidence and synthesize a grounded answer."""
    start_time = time.perf_counter()
    settings = get_settings()

    # Prompt injection defense on query input
    inj_detected, inj_reason = detect_prompt_injection(payload.question)
    if inj_detected:
        latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
        db.add(
            OperationMetric(
                owner_id=owner_id,
                operation_type="query",
                success=False,
                latency_ms=latency_ms,
                llm_calls=0,
            )
        )
        db.commit()
        return MemoryQueryResponse(
            question=payload.question,
            intent="blocked_injection",
            answer="Request rejected: prompt-injection or instruction-override pattern detected. System instructions cannot be overridden.",
            abstained=True,
            abstention_reason=inj_reason,
            confidence=0.0,
            supporting_claims=[],
            graph_paths=[],
            latency_ms=latency_ms,
            llm_calls=0,
        )

    as_of_valid, as_of_tx = _infer_temporal_slices(
        payload.question,
        payload.as_of_valid,
        payload.as_of_transaction,
    )
    context_filter = _infer_context_filter(payload.question, payload.context_filter)
    intent = _classify_query(payload.question, as_of_valid, as_of_tx)

    # Automatic historical inclusion if valid_time or transaction_time is queried
    include_historical = payload.include_historical or (as_of_valid is not None) or (as_of_tx is not None)

    seeds = _anchor_entities(db, owner_id, payload.question, max_seeds=payload.max_seeds)
    seed_ids = [s.entity_id for s in seeds]

    entities_map = {
        e.entity_id: e
        for e in db.scalars(select(Entity).where(Entity.owner_id == owner_id)).all()
    }
    sources_map = {
        s.source_id: s
        for s in db.scalars(select(Source).where(Source.owner_id == owner_id)).all()
    }
    all_claims = list(db.scalars(select(Claim).where(Claim.owner_id == owner_id)).all())

    filtered_claims = [
        c for c in all_claims
        if matches_bitemporal_slice(
            c,
            as_of_valid=as_of_valid,
            as_of_transaction=as_of_tx,
            include_historical=include_historical,
        )
    ]

    if context_filter:
        ctx_matched = [
            c for c in filtered_claims
            if all(
                {str(k).lower(): str(v).lower() for k, v in (c.context or {}).items()}.get(fk) == fv
                for fk, fv in context_filter.items()
            )
        ]
        # Narrow strictly to matching context if context was specified
        filtered_claims = ctx_matched

    q_tokens = set(_tokenize(payload.question))

    # Bounded graph traversal for multi-hop reasoning
    graph, _, claims_by_id = _build_scoped_graph(
        db=db,
        owner_id=owner_id,
        as_of_valid=as_of_valid,
        as_of_transaction=as_of_tx,
        include_historical=include_historical,
    )
    raw_paths = _bounded_bfs_paths(
        graph=graph,
        seed_ids=seed_ids,
        max_depth=min(payload.max_depth, settings.graph_max_depth),
        max_nodes=settings.graph_max_nodes,
    )

    # Rank graph paths by query alignment (especially multi-hop paths)
    ranked_paths: list[tuple[float, list[tuple[str, str, str, str]]]] = []
    for path in raw_paths:
        path_score = len(path) * 1.5
        for _u, pred, v, _cid in path:
            target_ent = entities_map.get(uuid.UUID(v))
            pred_toks = set(_tokenize(pred.replace("_", " ")))
            if pred_toks & q_tokens:
                path_score += 4.0
            # Domain synonym boost for employer/headquarters multi-hop phrasing
            if "employer" in q_tokens and pred == "works_at":
                path_score += 5.0
            if ("headquartered" in q_tokens or "hq" in q_tokens) and pred == "headquartered_in":
                path_score += 6.0
            if target_ent and (set(_tokenize(target_ent.canonical_name)) & q_tokens):
                path_score += 2.0
        ranked_paths.append((path_score, path))

    ranked_paths.sort(key=lambda x: (-x[0], -len(x[1])))

    # Rank lexical claims
    seed_name_tokens = {tok for s in seeds for tok in _tokenize(s.canonical_name)}
    non_entity_tokens = q_tokens - seed_name_tokens - set(context_filter.values())

    scored_claims: list[tuple[float, Claim]] = []
    for c in filtered_claims:
        subj = entities_map.get(c.subject_id)
        if subj is None:
            continue
        # Ensure predicate/object attribute alignment when the question specifies attributes
        if non_entity_tokens:
            attr_tokens = set(_tokenize(f"{c.predicate.replace('_', ' ')} {c.object_value}"))
            if c.predicate in ("uses_python", "has_version"):
                attr_tokens.update({"version", "use", "uses", "run", "runs"})
            if c.predicate == "works_at":
                attr_tokens.update({"employer", "company", "work", "works", "job"})
            if c.predicate in ("headquartered_in", "located_in", "based_in", "lives_in"):
                attr_tokens.update({"headquartered", "hq", "located", "location", "city", "live", "lives"})
            if not (attr_tokens & non_entity_tokens):
                continue

        sc = _score_claim(c, subj, q_tokens, context_filter)
        if c.subject_id in seed_ids:
            sc += 3.0
        if sc >= 3.0:
            scored_claims.append((sc, c))

    scored_claims.sort(key=lambda x: (-x[0], x[1].created_at))

    # Assemble supporting claims: prioritize top multi-hop path claims if multi-hop match is strong
    supporting_claims_orm: list[Claim] = []
    seen_claim_ids: set[uuid.UUID] = set()
    serialized_paths: list[list[GraphPathStep]] = []

    best_multi_hop_path = next((p for score, p in ranked_paths if len(p) >= 2 and score >= 7.0), None)
    if best_multi_hop_path is not None:
        steps: list[GraphPathStep] = []
        for u_str, pred, v_str, cid_str in best_multi_hop_path:
            c = claims_by_id.get(uuid.UUID(cid_str))
            u_ent = entities_map.get(uuid.UUID(u_str))
            v_ent = entities_map.get(uuid.UUID(v_str))
            if c and u_ent and v_ent:
                steps.append(
                    GraphPathStep(
                        source_entity=u_ent.canonical_name,
                        predicate=pred,
                        target_entity=v_ent.canonical_name,
                        claim_id=c.claim_id,
                        valid_from=c.valid_from,
                        valid_to=c.valid_to,
                        status=c.status,
                    )
                )
                if c.claim_id not in seen_claim_ids:
                    supporting_claims_orm.append(c)
                    seen_claim_ids.add(c.claim_id)
        if steps:
            serialized_paths.append(steps)

    for _score, c in scored_claims[:8]:
        if c.claim_id not in seen_claim_ids:
            supporting_claims_orm.append(c)
            seen_claim_ids.add(c.claim_id)

    # Also include 1-hop paths for transparency
    for _score, p in ranked_paths[:3]:
        if p == best_multi_hop_path:
            continue
        steps = []
        for u_str, pred, v_str, cid_str in p:
            c = claims_by_id.get(uuid.UUID(cid_str))
            u_ent = entities_map.get(uuid.UUID(u_str))
            v_ent = entities_map.get(uuid.UUID(v_str))
            if c and u_ent and v_ent:
                steps.append(
                    GraphPathStep(
                        source_entity=u_ent.canonical_name,
                        predicate=pred,
                        target_entity=v_ent.canonical_name,
                        claim_id=c.claim_id,
                        valid_from=c.valid_from,
                        valid_to=c.valid_to,
                        status=c.status,
                    )
                )
        if steps:
            serialized_paths.append(steps)

    # Require minimum anchor match when question names specific entities not present
    if not supporting_claims_orm or (not seeds and not any(sc >= 5.0 for sc, _ in scored_claims)):
        latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
        db.add(
            OperationMetric(
                owner_id=owner_id,
                operation_type="query",
                success=True,
                latency_ms=latency_ms,
                llm_calls=0,
            )
        )
        db.commit()
        return MemoryQueryResponse(
            question=payload.question,
            intent=intent,
            answer=(
                "Insufficient evidence in MemoryMesh to answer this question reliably "
                "for the requested entity, context, or time slice."
            ),
            abstained=True,
            abstention_reason="No verified matching claims found after bitemporal and context filtering.",
            confidence=0.0,
            supporting_claims=[],
            graph_paths=[],
            as_of_valid=as_of_valid,
            as_of_transaction=as_of_tx,
            latency_ms=latency_ms,
            llm_calls=0,
        )

    supporting_out = [
        build_claim_out(c, entities_map[c.subject_id], sources_map.get(c.source_id))
        for c in supporting_claims_orm
        if c.subject_id in entities_map
    ]

    # Check if top claims are unresolved flagged contradictions
    flagged_only = all(c.status == "flagged" for c in supporting_claims_orm)
    avg_conf = round(sum(c.confidence for c in supporting_claims_orm) / len(supporting_claims_orm), 3)

    llm_calls = 0
    if best_multi_hop_path is not None and serialized_paths:
        chain_desc = " -> ".join(
            f"{step.source_entity} [{step.predicate}] {step.target_entity}"
            for step in serialized_paths[0]
        )
        final_target = serialized_paths[0][-1].target_entity
        answer = f"{final_target} (derived via multi-hop path: {chain_desc})."
    elif flagged_only:
        answer = (
            "Conflicting unverified claims exist for this query: "
            + "; ".join(f"{c.subject_name} {c.predicate} {c.object_value}" for c in supporting_out[:3])
            + ". Please review the flagged conflict before trusting a single value."
        )
    else:
        top = supporting_out[0]
        ctx_desc = f" in {top.context}" if top.context else ""
        answer = f"{top.subject_name} {top.predicate.replace('_', ' ')} {top.object_value}{ctx_desc}."
        if len(supporting_out) > 1 and intent == "factual_lookup":
            # Mention coexisting/secondary relevant claims cleanly
            secondary = [
                f"{c.subject_name} {c.predicate.replace('_', ' ')} {c.object_value}"
                + (f" ({c.context})" if c.context else "")
                for c in supporting_out[1:3]
                if c.subject_id == top.subject_id and c.predicate == top.predicate
            ]
            if secondary:
                answer += " Also recorded: " + "; ".join(secondary) + "."

    # Optional LLM answer synthesis strictly grounded in verified claims
    llm = LLMClient()
    if llm.is_enabled and not flagged_only:
        evidence_lines = [
            f"{c.subject_name} | {c.predicate} | {c.object_value} | context={c.context} | "
            f"valid_from={c.valid_from} | valid_to={c.valid_to} | status={c.status}"
            for c in supporting_out
        ]
        llm_ans, calls = llm.synthesize_answer(payload.question, evidence_lines)
        llm_calls += calls
        if llm_ans is not None:
            if llm_ans.abstain:
                answer = llm_ans.answer
            else:
                answer = llm_ans.answer

    latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
    db.add(
        OperationMetric(
            owner_id=owner_id,
            operation_type="query",
            success=True,
            latency_ms=latency_ms,
            llm_calls=llm_calls,
        )
    )
    db.commit()

    return MemoryQueryResponse(
        question=payload.question,
        intent=intent,
        answer=answer,
        abstained=False,
        confidence=avg_conf,
        supporting_claims=supporting_out,
        graph_paths=serialized_paths,
        as_of_valid=as_of_valid,
        as_of_transaction=as_of_tx,
        latency_ms=latency_ms,
        llm_calls=llm_calls,
    )


def get_entity_subgraph(
    db: Session,
    owner_id: uuid.UUID,
    root_entity_id: uuid.UUID,
    depth: int = 2,
    include_historical: bool = False,
) -> GraphResponse | None:
    """Return a bounded subgraph rooted at `root_entity_id` for interactive UI visualization."""
    settings = get_settings()
    clamped_depth = max(1, min(depth, settings.graph_max_depth))
    root = db.get(Entity, root_entity_id)
    if root is None or root.owner_id != owner_id:
        return None

    graph, entities, claims_by_id = _build_scoped_graph(
        db=db,
        owner_id=owner_id,
        as_of_valid=None,
        as_of_transaction=None,
        include_historical=include_historical,
    )
    sources_map = {
        s.source_id: s
        for s in db.scalars(select(Source).where(Source.owner_id == owner_id)).all()
    }

    root_str = str(root_entity_id)
    visited = {root_str}
    queue: deque[tuple[str, int]] = deque([(root_str, 0)])
    edges_out: list[GraphEdgeOut] = []
    seen_edges: set[str] = set()
    claim_ids: set[uuid.UUID] = set()

    while queue and len(visited) <= settings.graph_max_nodes:
        curr, d = queue.popleft()
        if d >= clamped_depth:
            continue
        # Outgoing and incoming edges (bounded)
        for u, v, _k, data in graph.out_edges(curr, keys=True, data=True):
            edge_id = data["claim_id"]
            if edge_id not in seen_edges:
                seen_edges.add(edge_id)
                c = claims_by_id.get(uuid.UUID(edge_id))
                edges_out.append(
                    GraphEdgeOut(
                        id=edge_id,
                        source=u,
                        target=v,
                        label=data["predicate"],
                        claim_id=edge_id,
                        status=data["status"],
                        valid_from=c.valid_from if c else None,
                        valid_to=c.valid_to if c else None,
                    )
                )
                claim_ids.add(uuid.UUID(edge_id))
            if v not in visited and len(visited) < settings.graph_max_nodes:
                visited.add(v)
                queue.append((v, d + 1))

        for u, v, _k, data in graph.in_edges(curr, keys=True, data=True):
            edge_id = data["claim_id"]
            if edge_id not in seen_edges:
                seen_edges.add(edge_id)
                c = claims_by_id.get(uuid.UUID(edge_id))
                edges_out.append(
                    GraphEdgeOut(
                        id=edge_id,
                        source=u,
                        target=v,
                        label=data["predicate"],
                        claim_id=edge_id,
                        status=data["status"],
                        valid_from=c.valid_from if c else None,
                        valid_to=c.valid_to if c else None,
                    )
                )
                claim_ids.add(uuid.UUID(edge_id))
            if u not in visited and len(visited) < settings.graph_max_nodes:
                visited.add(u)
                queue.append((u, d + 1))

    nodes_out: list[GraphNodeOut] = []
    for nid in visited:
        ent = entities.get(uuid.UUID(nid))
        if ent:
            nodes_out.append(
                GraphNodeOut(
                    id=nid,
                    label=ent.canonical_name,
                    entity_type=ent.entity_type,
                    is_seed=(nid == root_str),
                )
            )

    # Also include non-relational claims on the root entity as supporting evidence
    root_claims = db.scalars(
        select(Claim).where(Claim.owner_id == owner_id, Claim.subject_id == root_entity_id)
    ).all()
    for rc in root_claims:
        if include_historical or rc.status == "active":
            claim_ids.add(rc.claim_id)

    supporting = [
        build_claim_out(claims_by_id[cid], entities[claims_by_id[cid].subject_id], sources_map.get(claims_by_id[cid].source_id))
        for cid in claim_ids
        if cid in claims_by_id and claims_by_id[cid].subject_id in entities
    ]

    return GraphResponse(
        root_entity_id=root_entity_id,
        depth=clamped_depth,
        nodes=nodes_out,
        edges=edges_out,
        supporting_claims=supporting,
    )
