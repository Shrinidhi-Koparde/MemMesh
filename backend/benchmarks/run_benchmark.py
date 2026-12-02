"""Execute the 220-case MemoryMesh benchmark suite and measure latency, memory, and accuracy."""

from datetime import datetime
import json
import os
from pathlib import Path
import tempfile
import time
import tracemalloc

from app.core.config import get_settings
from app.core.database import Base, get_session_factory, init_engine
from app.core.security import hash_password
from app.models import User
from app.schemas import MemoryAddRequest, MemoryQueryRequest
from app.services.ingestion import ingest_memory
from app.services.retrieval import query_memory
from benchmarks.dataset import build_benchmark_dataset


def run_benchmark() -> dict:
    tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp_db.close()

    os.environ["APP_ENV"] = "test"
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp_db.name}"
    os.environ["JWT_SECRET_KEY"] = "benchmark-secret-key-at-least-32-chars"
    os.environ["LLM_PROVIDER"] = "none"
    get_settings.cache_clear()

    engine = init_engine(os.environ["DATABASE_URL"])
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session_factory = get_session_factory()

    ingestion_cases, query_cases = build_benchmark_dataset()

    tracemalloc.start()
    overall_start = time.perf_counter()

    conflict_correct = 0
    conflict_total = len(ingestion_cases)
    latencies_ms: list[float] = []
    total_llm_calls = 0

    bench_pw_hash = hash_password("BenchPass123!")

    # Evaluate 100 ingestion / conflict cases
    with session_factory() as db:
        user = User(
            email="bench_ingest@example.com",
            username="bench_ingest",
            password_hash=bench_pw_hash,
            role="user",
        )
        db.add(user)
        db.commit()

        for case in ingestion_cases:
            for stmt in case.setup_statements:
                ingest_memory(db, user.user_id, MemoryAddRequest(content=stmt))
            resp = ingest_memory(db, user.user_id, MemoryAddRequest(content=case.incoming_statement))
            latencies_ms.append(resp.processing_ms)
            total_llm_calls += resp.llm_calls
            if resp.results and resp.results[0].decision == case.expected_decision:
                conflict_correct += 1

    # Evaluate 120 retrieval / temporal / multi-hop / abstention / injection cases
    temporal_correct = temporal_total = 0
    multihop_correct = multihop_total = 0
    abstention_correct = abstention_total = 0
    provenance_correct = provenance_total = 0
    tp = fp = fn = 0

    for qcase in query_cases:
        with session_factory() as db:
            # Isolated owner per query case to avoid cross-case entity collisions
            user = User(
                email=f"{qcase.case_id}@bench.local",
                username=qcase.case_id,
                password_hash=bench_pw_hash,
                role="user",
            )
            db.add(user)
            db.commit()

            for stmt, rec_iso in qcase.setup_statements:
                rec_dt = datetime.fromisoformat(rec_iso.replace("Z", "+00:00")) if rec_iso else None
                ingest_memory(db, user.user_id, MemoryAddRequest(content=stmt), recorded_at_override=rec_dt)

            qresp = query_memory(
                db,
                user.user_id,
                MemoryQueryRequest(
                    question=qcase.question,
                    as_of_valid=qcase.as_of_valid,
                    as_of_transaction=qcase.as_of_transaction,
                ),
            )
            latencies_ms.append(qresp.latency_ms)
            total_llm_calls += qresp.llm_calls

            if qcase.expected_abstain:
                abstention_total += 1
                if qresp.abstained:
                    abstention_correct += 1
                else:
                    fp += 1
            else:
                has_answer = (
                    not qresp.abstained
                    and qcase.expected_answer_substring is not None
                    and qcase.expected_answer_substring in qresp.answer
                    and len(qresp.supporting_claims) >= qcase.expected_min_claims
                )
                if has_answer:
                    tp += 1
                else:
                    fn += 1

                provenance_total += 1
                if qresp.supporting_claims and all(c.provenance is not None for c in qresp.supporting_claims):
                    provenance_correct += 1

                if qcase.category in ("historical_queries", "late_arriving_bitemporal"):
                    temporal_total += 1
                    if has_answer:
                        temporal_correct += 1
                elif qcase.category == "multi_hop":
                    multihop_total += 1
                    if has_answer and len(qresp.graph_paths) >= 1:
                        multihop_correct += 1

    total_time_s = round(time.perf_counter() - overall_start, 3)
    current_mem, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    precision = round(tp / max(1, tp + fp), 4)
    recall = round(tp / max(1, tp + fn), 4)

    report = {
        "total_cases": conflict_total + len(query_cases),
        "ingestion_conflict_cases": conflict_total,
        "query_cases": len(query_cases),
        "conflict_classification_accuracy": round(conflict_correct / conflict_total, 4),
        "retrieval_precision": precision,
        "retrieval_recall": recall,
        "temporal_accuracy": round(temporal_correct / max(1, temporal_total), 4),
        "multi_hop_accuracy": round(multihop_correct / max(1, multihop_total), 4),
        "provenance_accuracy": round(provenance_correct / max(1, provenance_total), 4),
        "abstention_accuracy": round(abstention_correct / max(1, abstention_total), 4),
        "avg_latency_ms": round(sum(latencies_ms) / max(1, len(latencies_ms)), 3),
        "max_latency_ms": round(max(latencies_ms) if latencies_ms else 0.0, 3),
        "total_llm_calls": total_llm_calls,
        "peak_memory_mb": round(peak_mem / (1024 * 1024), 2),
        "total_runtime_seconds": total_time_s,
    }

    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    try:
        os.unlink(tmp_db.name)
    except OSError:
        pass

    return report


if __name__ == "__main__":
    results = run_benchmark()
    print(json.dumps(results, indent=2))
    out_path = Path(__file__).resolve().parents[2] / "docs" / "benchmark_results.json"
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    except OSError:
        pass
