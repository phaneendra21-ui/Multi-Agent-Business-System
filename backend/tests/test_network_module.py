"""Tests for upgraded Network Relationship Intelligence & Management module."""
from fastapi.testclient import TestClient
from app.main import app
from tests.conftest import login_or_register


def _user(email: str, name: str) -> TestClient:
    c = TestClient(app)
    login_or_register(c, email=email, password="StrongPass123!", display_name=name)
    return c


def test_network_full_lifecycle_verification_linking_and_isolation():
    owner = _user("net_owner@stratwise.local", "Network Owner")
    other = _user("net_other@stratwise.local", "Network Other")

    bid = owner.post("/api/businesses", json={"name": "CampusCart Network Test", "idea": "Scheduled grocery delivery for Pune hostel clusters."}).json()["id"]
    an_res = owner.post("/api/analyses", json={"business_id": bid, "mode": "demo"})
    assert an_res.status_code in (200, 202)
    aid = an_res.json()["id"]

    # Create relationship WITH source_url -> MUST remain strictly 'unverified'
    created = owner.post("/api/growth/network", json={
        "business_id": bid,
        "entity_name": "Local Fresh Produce Supplier",
        "relationship_type": "supplier",
        "location": "Pune, India",
        "description": "Wholesale vegetable and dairy supplier near Wakad.",
        "business_relevance": "Supports sourcing cost validation for weekly bundles.",
        "source_url": "https://example.org/supplier-listing",
        "tags": ["produce", "cold-chain"],
        "follow_up_date": "2026-12-28",
    })
    assert created.status_code == 201
    rid = created.json()["id"]
    assert created.json()["verification_status"] == "unverified"
    assert created.json()["origin"] == "user_supplied"

    # Link options return completed analysis + priorities
    opts = owner.get(f"/api/growth/network/options/{bid}")
    assert opts.status_code == 200
    assert any(a["id"] == aid for a in opts.json()["analyses"])

    # Edit contact info & strategic association (verification_status MUST stay unverified!)
    edited = owner.patch(f"/api/growth/network/{rid}", json={
        "contact_person": "Rohan Kulkarni",
        "contact_email": "sales@freshproduce.example",
        "relationship_owner": "Ops Lead",
        "linked_analysis_id": aid,
        "linked_recommendation": "Get supplier, spoilage and last-mile cost quotes",
    })
    assert edited.status_code == 200
    body = edited.json()
    assert body["contact_person"] == "Rohan Kulkarni"
    assert body["verification_status"] == "unverified"
    assert body["linked_analysis_id"] == aid
    assert body["linked_analysis_summary"]["id"] == aid

    # Explicit verification workflow: pending -> verified -> rejected
    v1 = owner.post(f"/api/growth/network/{rid}/verify", json={
        "verification_status": "pending_verification",
        "verification_notes": "Requested rate card and FSSAI number.",
        "verification_source": "Phone call log",
    })
    assert v1.status_code == 200 and v1.json()["verification_status"] == "pending_verification"
    assert v1.json()["verified_at"] is None

    v2 = owner.post(f"/api/growth/network/{rid}/verify", json={
        "verification_status": "verified",
        "verification_notes": "Rate card received and license confirmed.",
        "verification_source": "FSSAI registry + quote PDF",
    })
    assert v2.status_code == 200 and v2.json()["verification_status"] == "verified"
    assert v2.json()["verified_at"] is not None
    assert v2.json()["origin"] == "user_supplied"

    # Summary & filters
    summ = owner.get(f"/api/growth/network/summary?business_id={bid}").json()
    assert summ["total"] == 1 and summ["verified"] == 1
    assert summ["by_type"] == [{"type": "supplier", "count": 1}]

    filtered = owner.get(f"/api/growth/network?business_id={bid}&verification_status=verified&location=pune&sort=follow_up").json()
    assert len(filtered) == 1 and filtered[0]["id"] == rid
    assert owner.get(f"/api/growth/network?business_id={bid}&verification_status=unverified").json() == []

    # Cross-user IDOR strictly blocked (404)
    assert other.get(f"/api/growth/network/{rid}").status_code == 404
    assert other.get(f"/api/growth/network/options/{bid}").status_code == 404
    assert other.patch(f"/api/growth/network/{rid}", json={"notes": "hijack"}).status_code == 404
    assert other.post(f"/api/growth/network/{rid}/verify", json={"verification_status": "rejected"}).status_code == 404
    assert other.post(f"/api/growth/network/{rid}/archive").status_code == 404
    assert other.delete(f"/api/growth/network/{rid}").status_code == 404

    # Archive & restore
    assert owner.post(f"/api/growth/network/{rid}/archive").json()["archived_at"] is not None
    assert owner.get(f"/api/growth/network?business_id={bid}").json() == []
    assert len(owner.get(f"/api/growth/network?business_id={bid}&include_archived=true").json()) == 1
    assert owner.post(f"/api/growth/network/{rid}/restore").json()["archived_at"] is None

    # Rejected clears verified_at
    v3 = owner.post(f"/api/growth/network/{rid}/verify", json={"verification_status": "rejected", "verification_notes": "Pricing above threshold."})
    assert v3.json()["verification_status"] == "rejected" and v3.json()["verified_at"] is None

    # Safe delete
    assert owner.delete(f"/api/growth/network/{rid}").status_code == 204
    assert owner.get(f"/api/growth/network/{rid}").status_code == 404
