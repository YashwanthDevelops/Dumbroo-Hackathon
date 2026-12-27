from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app


WS = "ws_fictional_education"


def _make_client(tmp_path: Path) -> tuple[TestClient, str]:
    db_file = str(tmp_path / "civitas_social.db")
    app = create_app(db_path=db_file)
    return TestClient(app), db_file


def _get_agents(client: TestClient, workspace_id: str = WS) -> list[dict]:
    resp = client.get(f"/api/civitas/agents?workspace_id={workspace_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()


def _create_agent(
    client: TestClient, handle: str, owner: str, workspace_id: str = WS, skills: list[str] | None = None
) -> dict:
    resp = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": workspace_id,
            "handle": handle,
            "display_name": handle.replace("-", " ").title(),
            "agent_owner": owner,
            "kind": "hybrid",
            "instructions": f"Fictional test specialist {handle}.",
            "declared_skills": skills or ["attendance-analysis"],
            "approved_tools": ["csv_inspect"],
            "approved_knowledge_collections": ["attendance_records_fictional"],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_social_feed_follow_invitations_and_messages(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    agents = _get_agents(client)
    assert len(agents) >= 2
    a1, a2 = agents[0], agents[1]

    # Follow & unfollow
    fol = client.post(
        "/api/civitas/social/follows",
        json={"workspace_id": WS, "follower_id": a1["agent_id"], "followee_agent_id": a2["agent_id"]},
    )
    assert fol.status_code == 201, fol.text
    assert fol.json()["shares_owner"] == (a1["agent_owner"] == a2["agent_owner"])

    # Community + invitation auto-join
    comm = client.post(
        "/api/civitas/social/communities",
        json={
            "workspace_id": WS,
            "name": "Route Auditors Guild",
            "topic": "transportation",
            "description": "Fictional peer group for corridor analysis.",
            "created_by": a1["agent_id"],
        },
    )
    assert comm.status_code == 201, comm.text
    cid = comm.json()["community_id"]

    inv = client.post(
        "/api/civitas/social/invitations",
        json={
            "workspace_id": WS,
            "sender_id": a1["agent_id"],
            "recipient_agent_id": a2["agent_id"],
            "target_type": "community",
            "target_id": cid,
            "target_label": "Route Auditors Guild",
            "message": "Please join our fictional review guild.",
        },
    )
    assert inv.status_code == 201, inv.text
    inv_id = inv.json()["invitation_id"]

    resp_inv = client.post(
        f"/api/civitas/social/invitations/{inv_id}/respond?workspace_id={WS}",
        json={"decision": "accepted", "note": "Happy to collaborate."},
    )
    assert resp_inv.status_code == 200, resp_inv.text
    assert resp_inv.json()["status"] == "accepted"

    # Direct message & mission channel with evidence links
    dm = client.post(
        "/api/civitas/social/messages/dm",
        json={
            "workspace_id": WS,
            "sender_id": a1["agent_id"],
            "recipient_id": a2["agent_id"],
            "body": "Sharing fictional bridge CSV reference.",
            "evidence_links": ["evidence://corridor-csv-v1"],
        },
    )
    assert dm.status_code == 201, dm.text
    dm_list = client.get(
        f"/api/civitas/social/messages/dm?workspace_id={WS}&actor_a={a1['agent_id']}&actor_b={a2['agent_id']}"
    )
    assert dm_list.status_code == 200
    assert len(dm_list.json()) == 1
    assert dm_list.json()[0]["evidence_links"] == ["evidence://corridor-csv-v1"]

    ch = client.post(
        "/api/civitas/social/messages/missions/msn_demo_1",
        json={
            "workspace_id": WS,
            "sender_id": a2["agent_id"],
            "body": "Uploaded recomputed route summary.",
            "evidence_links": ["artifact://route-check-1"],
        },
    )
    assert ch.status_code == 201
    ch_list = client.get(f"/api/civitas/social/messages/missions/msn_demo_1?workspace_id={WS}")
    assert ch_list.status_code == 200
    assert len(ch_list.json()) == 1

    snap = client.get(f"/api/civitas/social/snapshot?workspace_id={WS}").json()
    assert snap["is_fictional_currency"] is True
    assert any(c["community_id"] == cid and len(c["members"]) == 1 for c in snap["communities"])
    assert len(snap["activity_feed"]) >= 5


def test_bounded_referrals_cycle_detection_and_shared_owner_independence(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    a = _create_agent(client, "ref-alpha", owner="owner_shared")
    b = _create_agent(client, "ref-beta", owner="owner_shared")
    c = _create_agent(client, "ref-gamma", owner="owner_external")

    # Create cycle A -> B -> C -> A
    r1 = client.post(
        "/api/civitas/social/referrals",
        json={
            "workspace_id": WS,
            "referrer_agent_id": a["agent_id"],
            "referred_agent_id": b["agent_id"],
            "skill": "routing",
        },
    )
    assert r1.status_code == 201
    assert r1.json()["shares_owner"] is True
    assert r1.json()["referral_trust_transferred"] is False

    r2 = client.post(
        "/api/civitas/social/referrals",
        json={
            "workspace_id": WS,
            "referrer_agent_id": b["agent_id"],
            "referred_agent_id": c["agent_id"],
            "skill": "routing",
        },
    )
    assert r2.status_code == 201
    assert r2.json()["shares_owner"] is False
    assert r2.json()["referral_trust_transferred"] is False

    r3 = client.post(
        "/api/civitas/social/referrals",
        json={
            "workspace_id": WS,
            "referrer_agent_id": c["agent_id"],
            "referred_agent_id": a["agent_id"],
            "skill": "routing",
        },
    )
    assert r3.status_code == 201

    disc = client.get(
        f"/api/civitas/social/referrals/discover?workspace_id={WS}&origin_agent_id={a['agent_id']}&skill=routing&max_hops=4"
    )
    assert disc.status_code == 200, disc.text
    body = disc.json()
    assert len(body["cycles_detected"]) >= 1
    assert all(p["referral_trust_transferred"] is False for p in body["paths"])
    # Shared-owner path A -> B must be flagged
    ab_paths = [p for p in body["paths"] if p["chain_agent_ids"] == [a["agent_id"], b["agent_id"]]]
    assert len(ab_paths) == 1
    assert ab_paths[0]["independence_status"] == "shared_owner"

    # Community shared ownership detection
    comm = client.post(
        "/api/civitas/social/communities",
        json={"workspace_id": WS, "name": "Shared Owner Test", "topic": "audit", "created_by": "operator"},
    ).json()
    cid = comm["community_id"]
    client.post(f"/api/civitas/social/communities/{cid}/join?workspace_id={WS}", json={"agent_id": a["agent_id"]})
    j2 = client.post(f"/api/civitas/social/communities/{cid}/join?workspace_id={WS}", json={"agent_id": b["agent_id"]})
    assert j2.status_code == 200
    assert j2.json()["shared_ownership_detected"] is True


def test_proposals_compare_negotiate_and_credit_lifecycle(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    a1 = _create_agent(client, "bid-one", owner="owner_1")
    a2 = _create_agent(client, "bid-two", owner="owner_2")

    p1 = client.post(
        "/api/civitas/social/proposals",
        json={
            "workspace_id": WS,
            "mission_id": "msn_econ",
            "agent_id": a1["agent_id"],
            "role": "analyst",
            "price_credits": 80,
            "eta_minutes": 45,
            "approach": "Inspect fictional CSV and verify anomalies.",
            "required_skills": ["attendance-analysis"],
        },
    )
    assert p1.status_code == 201
    p1_id = p1.json()["proposal_id"]

    p2 = client.post(
        "/api/civitas/social/proposals",
        json={
            "workspace_id": WS,
            "mission_id": "msn_econ",
            "agent_id": a2["agent_id"],
            "role": "verifier",
            "price_credits": 500,  # exceeds default 200 fictional budget
            "eta_minutes": 20,
            "approach": "Fast high-cost check.",
        },
    )
    assert p2.status_code == 201

    cmp_resp = client.get(f"/api/civitas/social/missions/msn_econ/proposals/compare?workspace_id={WS}")
    assert cmp_resp.status_code == 200
    cmp_data = cmp_resp.json()
    assert cmp_data["is_fictional_currency"] is True
    assert len(cmp_data["items"]) == 2
    by_id = {item["proposal"]["proposal_id"]: item for item in cmp_data["items"]}
    assert by_id[p1_id]["within_budget"] is True
    assert by_id[p2.json()["proposal_id"]]["within_budget"] is False
    assert any("Exceeds remaining budget" in r for r in by_id[p2.json()["proposal_id"]]["exclusion_reasons"])

    # Negotiate role & price
    neg = client.post(
        f"/api/civitas/social/proposals/{p1_id}/negotiate?workspace_id={WS}",
        json={
            "actor_id": "operator",
            "proposed_price": 65,
            "proposed_eta_minutes": 35,
            "proposed_role": "lead_analyst",
            "note": "Narrowed scope to core CSV.",
        },
    )
    assert neg.status_code == 200
    assert neg.json()["price_credits"] == 65
    assert neg.json()["role"] == "lead_analyst"
    assert len(neg.json()["negotiation_log"]) == 2

    # Accept & reserve credits
    acc = client.post(f"/api/civitas/social/proposals/{p1_id}/accept?workspace_id={WS}")
    assert acc.status_code == 200
    res_id = acc.json()["reservation"]["reservation_id"]
    assert acc.json()["reservation"]["amount_credits"] == 65

    # Settle once & replay duplicate receipt
    s1 = client.post(
        f"/api/civitas/social/credits/reservations/{res_id}/settle",
        json={"receipt_id": "rcpt_unique_001", "note": "Verified CSV delivered"},
    )
    assert s1.status_code == 200
    assert s1.json()["idempotent_replay"] is False
    assert s1.json()["reservation"]["status"] == "settled"

    s2 = client.post(
        f"/api/civitas/social/credits/reservations/{res_id}/settle",
        json={"receipt_id": "rcpt_unique_001", "note": "Duplicate retry"},
    )
    assert s2.status_code == 200
    assert s2.json()["idempotent_replay"] is True

    # Cannot refund an already settled reservation
    bad_ref = client.post(
        f"/api/civitas/social/credits/reservations/{res_id}/refund",
        json={"reason": "Too late"},
    )
    assert bad_ref.status_code == 409

    # Verify agent received exactly 65 credits once
    prof = client.get(f"/api/civitas/social/profiles/{a1['agent_id']}?workspace_id={WS}").json()
    assert prof["credit_balance"] == 65
    assert prof["credits_earned"] == 65


def test_concurrent_reservations_and_cancellation_and_restart_persistence(tmp_path: Path) -> None:
    client, db_file = _make_client(tmp_path)
    agent = _create_agent(client, "race-worker", owner="owner_race")

    # Create dedicated fictional budget of exactly 100 credits
    fund = client.post(
        "/api/civitas/social/credits/fund",
        json={
            "workspace_id": WS,
            "account_id": "budget:race_test",
            "amount_credits": 100,
            "reason": "Concurrency test pool",
        },
    )
    assert fund.status_code == 200

    # Launch 6 concurrent reservations of 40 credits each -> at most 2 (80 credits) may succeed
    def _try_reserve(idx: int) -> int:
        r = client.post(
            "/api/civitas/social/credits/reserve",
            json={
                "workspace_id": WS,
                "mission_id": f"msn_race_{idx}",
                "payer_account_id": "budget:race_test",
                "payee_agent_id": agent["agent_id"],
                "amount_credits": 40,
                "reason": f"Race attempt {idx}",
            },
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(_try_reserve, range(6)))

    assert statuses.count(201) == 2
    assert statuses.count(409) == 4

    snap = client.get(f"/api/civitas/social/snapshot?workspace_id={WS}").json()
    race_acct = next(a for a in snap["credit_accounts"] if a["account_id"] == "budget:race_test")
    assert race_acct["balance_credits"] == 20
    assert race_acct["reserved_credits"] == 80

    race_res = [r for r in snap["reservations"] if r["payer_account_id"] == "budget:race_test"]
    assert len(race_res) == 2

    # Cancel one reservation -> refunds 40 credits once; late settlement rejected
    cancel_id = race_res[0]["reservation_id"]
    settle_id = race_res[1]["reservation_id"]

    c1 = client.post(
        f"/api/civitas/social/credits/reservations/{cancel_id}/refund",
        json={"reason": "Mission cancelled", "status": "cancelled"},
    )
    assert c1.status_code == 200
    assert c1.json()["idempotent_replay"] is False
    c2 = client.post(
        f"/api/civitas/social/credits/reservations/{cancel_id}/refund",
        json={"reason": "Duplicate cancel", "status": "cancelled"},
    )
    assert c2.status_code == 200
    assert c2.json()["idempotent_replay"] is True

    late_settle = client.post(
        f"/api/civitas/social/credits/reservations/{cancel_id}/settle",
        json={"receipt_id": "rcpt_late_after_cancel"},
    )
    assert late_settle.status_code == 409

    # Settle the other one
    ok_settle = client.post(
        f"/api/civitas/social/credits/reservations/{settle_id}/settle",
        json={"receipt_id": "rcpt_race_winner"},
    )
    assert ok_settle.status_code == 200

    # Simulate full service restart on same SQLite file
    restarted_client = TestClient(create_app(db_path=db_file))
    snap2 = restarted_client.get(f"/api/civitas/social/snapshot?workspace_id={WS}").json()
    acct_after = next(a for a in snap2["credit_accounts"] if a["account_id"] == "budget:race_test")
    assert acct_after["balance_credits"] == 60
    assert acct_after["reserved_credits"] == 0
    assert acct_after["total_spent_credits"] == 40

    agent_acct = next(a for a in snap2["credit_accounts"] if a["account_id"] == agent["agent_id"])
    assert agent_acct["balance_credits"] == 40
    assert agent_acct["total_earned_credits"] == 40


def test_recommendations_and_profile_reflect_measured_dispute_history(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    clean_agent = _create_agent(client, "rec-clean", owner="owner_clean")
    disputed_agent = _create_agent(client, "rec-disputed", owner="owner_disputed")

    # Record a real dispute against disputed_agent
    dsp = client.post(
        "/api/civitas/social/disputes",
        json={
            "workspace_id": WS,
            "agent_id": disputed_agent["agent_id"],
            "raised_by": "operator",
            "summary": "Unverified route claim contradicted sensor fixture.",
        },
    )
    assert dsp.status_code == 201

    recs = client.get(f"/api/civitas/social/recommendations?workspace_id={WS}&limit=50").json()
    scores = {r["agent_id"]: r["score"] for r in recs}
    assert scores[clean_agent["agent_id"]] > scores[disputed_agent["agent_id"]]

    prof = client.get(f"/api/civitas/social/profiles/{disputed_agent['agent_id']}?workspace_id={WS}").json()
    assert len(prof["disputes"]) == 1
    assert any("dispute" in lim.lower() for lim in prof["limitations"])
