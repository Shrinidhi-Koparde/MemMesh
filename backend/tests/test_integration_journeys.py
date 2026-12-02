"""End-to-end user journey integration tests."""


def test_complete_python_migration_and_historical_journey(client, user_a):
    # 1. Add Python 3.10 for Server A
    r1 = client.post(
        "/api/memory/add",
        json={
            "content": "Server A uses Python 3.10 in production.",
            "valid_from": "2026-01-01",
            "source_type": "system",
        },
        headers=user_a["headers"],
    )
    assert r1.status_code == 201
    old_id = r1.json()["results"][0]["claim"]["claim_id"]

    # 2. Add migration to Python 3.12
    r2 = client.post(
        "/api/memory/add",
        json={
            "content": "Server A migrated to Python 3.12 in production on February 15, 2026.",
            "source_type": "user",
        },
        headers=user_a["headers"],
    )
    assert r2.status_code == 201
    assert r2.json()["results"][0]["decision"] == "SUPERSEDE"
    new_id = r2.json()["results"][0]["claim"]["claim_id"]

    # 3. Verify old claim preserved, new claim current
    old_claim = client.get(f"/api/memory/{old_id}", headers=user_a["headers"]).json()
    new_claim = client.get(f"/api/memory/{new_id}", headers=user_a["headers"]).json()
    assert old_claim["status"] == "superseded"
    assert new_claim["status"] == "active"

    # 4. Ask for current version
    q_curr = client.post(
        "/api/memory/query",
        json={"question": "What Python version does Server A use in production?"},
        headers=user_a["headers"],
    )
    assert q_curr.status_code == 200
    assert "3.12" in q_curr.json()["answer"]
    assert any(c["claim_id"] == new_id for c in q_curr.json()["supporting_claims"])

    # 5. Ask for historical version (on Jan 15, 2026)
    q_hist = client.post(
        "/api/memory/query",
        json={"question": "What Python version did Server A use in production on January 15, 2026?"},
        headers=user_a["headers"],
    )
    assert q_hist.status_code == 200
    assert "3.10" in q_hist.json()["answer"]
    assert any(c["claim_id"] == old_id for c in q_hist.json()["supporting_claims"])

    # 6. Metrics reflect live DB counts
    metrics = client.get("/api/memory/metrics", headers=user_a["headers"]).json()
    assert metrics["total_claims"] == 2
    assert metrics["current_claims"] == 1
    assert metrics["historical_claims"] == 1
    assert metrics["successful_retrievals"] >= 2
