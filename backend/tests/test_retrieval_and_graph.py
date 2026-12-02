"""Retrieval, bounded graph traversal, multi-hop reasoning, and abstention tests."""


def test_multihop_graph_reasoning_and_evidence(client, user_a):
    r1 = client.post(
        "/api/memory/add",
        json={"content": "Alice works at Acme."},
        headers=user_a["headers"],
    )
    assert r1.status_code == 201
    alice_id = r1.json()["results"][0]["claim"]["subject_id"]

    r2 = client.post(
        "/api/memory/add",
        json={"content": "Acme is headquartered in Tallinn."},
        headers=user_a["headers"],
    )
    assert r2.status_code == 201

    q = client.post(
        "/api/memory/query",
        json={"question": "Where is Alice's employer headquartered?"},
        headers=user_a["headers"],
    )
    assert q.status_code == 200
    body = q.json()
    assert body["abstained"] is False
    assert "Tallinn" in body["answer"]
    # Must include BOTH supporting claims
    predicates = {c["predicate"] for c in body["supporting_claims"]}
    assert "works_at" in predicates
    assert "headquartered_in" in predicates
    assert len(body["graph_paths"]) >= 1

    # Subgraph endpoint returns bounded graph
    g = client.get(f"/api/memory/graph/{alice_id}?depth=2", headers=user_a["headers"])
    assert g.status_code == 200
    graph_data = g.json()
    labels = {n["label"] for n in graph_data["nodes"]}
    assert {"Alice", "Acme", "Tallinn"}.issubset(labels)


def test_abstention_on_missing_evidence(client, user_a):
    client.post(
        "/api/memory/add",
        json={"content": "Alice works at Acme."},
        headers=user_a["headers"],
    )
    q = client.post(
        "/api/memory/query",
        json={"question": "What is Bob's favorite programming language?"},
        headers=user_a["headers"],
    )
    assert q.status_code == 200
    body = q.json()
    assert body["abstained"] is True
    assert body["supporting_claims"] == []
    assert "Insufficient evidence" in body["answer"]

    # Unanswerable attribute on a known entity must also abstain
    q2 = client.post(
        "/api/memory/query",
        json={"question": "What is Alice's stock price in 2030?"},
        headers=user_a["headers"],
    )
    assert q2.status_code == 200
    assert q2.json()["abstained"] is True
