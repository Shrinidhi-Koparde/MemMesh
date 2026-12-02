"""Conflict classification (ADD/UPDATE/SUPERSEDE/COEXIST/REJECT/FLAG) and bitemporal tests."""

from datetime import datetime, timezone

from app.schemas import MemoryAddRequest
from app.services.ingestion import ingest_memory
from app.services.temporal import intervals_overlap, parse_temporal_value


def test_conflict_case1_supersede_preserves_history(client, user_a):
    # Existing: Server A uses Python 3.10 in production
    r1 = client.post(
        "/api/memory/add",
        json={"content": "Server A uses Python 3.10 in production."},
        headers=user_a["headers"],
    )
    assert r1.status_code == 201
    c1 = r1.json()["results"][0]["claim"]
    assert r1.json()["results"][0]["decision"] == "ADD"

    # Incoming: Server A migrated to Python 3.12 in production on February 15, 2026
    r2 = client.post(
        "/api/memory/add",
        json={"content": "Server A migrated to Python 3.12 in production on February 15, 2026."},
        headers=user_a["headers"],
    )
    assert r2.status_code == 201
    res2 = r2.json()["results"][0]
    assert res2["decision"] == "SUPERSEDE"
    assert res2["affected_claim_id"] == c1["claim_id"]
    assert res2["claim"]["supersedes_claim_id"] == c1["claim_id"]
    assert res2["claim"]["valid_from"].startswith("2026-02-15")

    # Old claim is preserved as superseded with closed valid_to
    old_claim = client.get(f"/api/memory/{c1['claim_id']}", headers=user_a["headers"]).json()
    assert old_claim["status"] == "superseded"
    assert old_claim["valid_to"].startswith("2026-02-15")


def test_conflict_case2_coexist_across_contexts(client, user_a):
    r1 = client.post(
        "/api/memory/add",
        json={"content": "Server A uses Python 3.10 in staging."},
        headers=user_a["headers"],
    )
    assert r1.status_code == 201
    assert r1.json()["results"][0]["decision"] == "ADD"

    r2 = client.post(
        "/api/memory/add",
        json={"content": "Server A uses Python 3.12 in production."},
        headers=user_a["headers"],
    )
    assert r2.status_code == 201
    assert r2.json()["results"][0]["decision"] == "COEXIST"

    claims = client.get("/api/memory/claims", headers=user_a["headers"]).json()["items"]
    active = [c for c in claims if c["status"] == "active"]
    assert len(active) == 2


def test_conflict_case3_flag_unresolved_contradiction_and_resolve(client, user_a):
    r1 = client.post(
        "/api/memory/add",
        json={"content": "Server A uses Python 3.12 in production."},
        headers=user_a["headers"],
    )
    assert r1.status_code == 201

    r2 = client.post(
        "/api/memory/add",
        json={"content": "Server A uses Python 3.11 in production during the same period."},
        headers=user_a["headers"],
    )
    assert r2.status_code == 201
    res2 = r2.json()["results"][0]
    assert res2["decision"] == "FLAG"
    assert res2["conflict_id"] is not None

    conflicts = client.get("/api/memory/conflicts?resolution_status=unresolved", headers=user_a["headers"]).json()
    assert conflicts["total"] == 1

    # Authorized user resolves the conflict
    resolved = client.post(
        f"/api/memory/resolve/{res2['conflict_id']}",
        json={"resolution": "keep_a", "reason": "Verified via deployment logs that 3.12 is running."},
        headers=user_a["headers"],
    )
    assert resolved.status_code == 200
    assert resolved.json()["resolution_status"] == "resolved_keep_a"
    assert resolved.json()["claim_a"]["verification_status"] == "verified"
    assert resolved.json()["claim_b"]["status"] == "rejected"


def test_ambiguous_date_is_not_invented(client, user_a):
    r = client.post(
        "/api/memory/add",
        json={"content": "Server A migrated to Python 3.12 in production recently."},
        headers=user_a["headers"],
    )
    assert r.status_code == 201
    body = r.json()
    assert body["needs_clarification"] is True
    assert body["results"][0]["claim"]["valid_from"] is None

    # Confirm parse_temporal_value rejects slash ambiguous dates
    dt, err = parse_temporal_value("03/04/2026")
    assert dt is None and err is not None


def test_temporal_interval_boundaries():
    t1 = datetime(2026, 2, 1, tzinfo=timezone.utc)
    t2 = datetime(2026, 2, 15, tzinfo=timezone.utc)
    t3 = datetime(2026, 3, 1, tzinfo=timezone.utc)
    # Half-open [t1, t2) and [t2, t3) do NOT overlap at boundary t2
    assert intervals_overlap(t1, t2, t2, t3) is False
    assert intervals_overlap(t1, t3, t2, t3) is True


def test_bitemporal_valid_time_vs_transaction_time(db_session, client, user_a):
    import uuid
    owner_id = uuid.UUID(user_a["user"]["user_id"])

    # On Feb 10, MemoryMesh records: Server A uses Python 3.10 in production (valid from Jan 1)
    ingest_memory(
        db=db_session,
        owner_id=owner_id,
        payload=MemoryAddRequest(
            content="Server A uses Python 3.10 in production.",
            valid_from="2026-01-01T00:00:00Z",
        ),
        recorded_at_override=datetime(2026, 2, 10, 12, 0, tzinfo=timezone.utc),
    )

    # On March 1, user reports late-arriving migration that happened on Feb 15
    ingest_memory(
        db=db_session,
        owner_id=owner_id,
        payload=MemoryAddRequest(
            content="Our production server migrated to Python 3.12 on February 15, 2026.",
        ),
        recorded_at_override=datetime(2026, 3, 1, 9, 0, tzinfo=timezone.utc),
    )

    # Also test exact Server A migration on March 1 with valid_from Feb 15
    ingest_memory(
        db=db_session,
        owner_id=owner_id,
        payload=MemoryAddRequest(
            content="Server A migrated to Python 3.12 in production on February 15, 2026.",
        ),
        recorded_at_override=datetime(2026, 3, 1, 9, 5, tzinfo=timezone.utc),
    )

    # Question 1: What was true for Server A on Feb 20? (valid_time = Feb 20) -> Python 3.12!
    q_valid = client.post(
        "/api/memory/query",
        json={
            "question": "What Python version did Server A use in production?",
            "as_of_valid": "2026-02-20T00:00:00Z",
        },
        headers=user_a["headers"],
    )
    assert q_valid.status_code == 200
    assert "3.12" in q_valid.json()["answer"]

    # Question 2: What did MemoryMesh KNOW on Feb 20? (transaction_time = Feb 20) -> Python 3.10!
    q_tx = client.post(
        "/api/memory/query",
        json={
            "question": "What Python version did Server A use in production?",
            "as_of_transaction": "2026-02-20T00:00:00Z",
        },
        headers=user_a["headers"],
    )
    assert q_tx.status_code == 200
    assert "3.10" in q_tx.json()["answer"]
