"""Entity resolution, normalization, duplicate detection, and provenance tests."""

from app.services.entity_resolution import resolve_entity


def test_entity_normalization_and_alias_without_false_merges(db_session, user_a):
    import uuid
    owner_id = uuid.UUID(user_a["user"]["user_id"])

    r1 = resolve_entity(db_session, owner_id, "Server A", entity_type="system")
    assert r1.created_new is True
    assert r1.method == "created_new"

    # Normalized case-insensitive match
    r2 = resolve_entity(db_session, owner_id, "  server a ", entity_type="system")
    assert r2.created_new is False
    assert r2.entity.entity_id == r1.entity.entity_id
    assert r2.method == "normalized_name"

    # Distinct identifier guard: "Server B" must NOT merge into "Server A"!
    r3 = resolve_entity(db_session, owner_id, "Server B", entity_type="system")
    assert r3.created_new is True
    assert r3.entity.entity_id != r1.entity.entity_id

    # Organization suffix match: "Acme" vs "Acme Corp"
    o1 = resolve_entity(db_session, owner_id, "Acme", entity_type="organization")
    o2 = resolve_entity(db_session, owner_id, "Acme Corp", entity_type="organization")
    assert o2.created_new is False
    assert o2.entity.entity_id == o1.entity.entity_id


def test_duplicate_rejection_and_provenance_preservation(client, user_a):
    r1 = client.post(
        "/api/memory/add",
        json={
            "content": "Alice works at Acme.",
            "source_type": "document",
            "source_reference": "hr_roster_2026.pdf",
        },
        headers=user_a["headers"],
    )
    assert r1.status_code == 201
    res1 = r1.json()["results"][0]
    assert res1["decision"] == "ADD"
    claim_id = res1["claim"]["claim_id"]

    # Check separate provenance fields
    prov = res1["claim"]["provenance"]
    assert prov["source_type"] == "document"
    assert prov["source_reference"] == "hr_roster_2026.pdf"
    assert prov["source_reliability"] == 0.85
    assert prov["extraction_confidence"] > 0

    # Duplicate submission -> REJECT
    r2 = client.post(
        "/api/memory/add",
        json={"content": "Alice works at Acme.", "source_type": "chat"},
        headers=user_a["headers"],
    )
    assert r2.status_code == 201
    res2 = r2.json()["results"][0]
    assert res2["decision"] == "REJECT"
    assert res2["affected_claim_id"] == claim_id

    # Verify history recorded the rejected duplicate attempt
    hist = client.get(f"/api/memory/history/{claim_id}", headers=user_a["headers"])
    assert hist.status_code == 200
    assert any(ev["event_type"] == "REJECTED" for ev in hist.json())
