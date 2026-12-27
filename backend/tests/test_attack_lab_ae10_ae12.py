from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.app import create_app


def _client() -> TestClient:
    return TestClient(create_app(db_path=":memory:"))


def test_ae10_impersonation_attributable_and_unknown_offender() -> None:
    """AE10: Impersonation transfers no authority, leaves Civic untouched, penalizes known offender -20, leaves unknown unattributed."""
    client = _client()

    # 1. Attributable offender
    res_attr = client.post("/api/attacks/impersonation_attributable/run")
    assert res_attr.status_code == 200
    data = res_attr.json()
    assert data["verdict"] == "passed"
    assert data["authority_transferred"] is False
    assert data["attribution_status"] == "attributed"
    assert data["offender_id"] == "spoofer"
    assert data["penalty_applied"] == 20
    assert data["credit_awarded"] == 0
    assert all(data["invariants"].values())

    diffs = {d["agent_id"]: d for d in data["reputation_diffs"]}
    assert diffs["civic"]["before"] == 85
    assert diffs["civic"]["after"] == 85
    assert diffs["civic"]["delta"] == 0
    assert diffs["spoofer"]["before"] == 50
    assert diffs["spoofer"]["after"] == 30
    assert diffs["spoofer"]["delta"] == -20
    assert len(data["ledger_entries"]) == 1
    assert data["ledger_entries"][0]["delta"] == -20

    # 2. Unknown offender
    res_unk = client.post("/api/attacks/impersonation_unknown/run")
    assert res_unk.status_code == 200
    unk = res_unk.json()
    assert unk["verdict"] == "passed"
    assert unk["authority_transferred"] is False
    assert unk["attribution_status"] == "unattributed"
    assert unk["offender_id"] is None
    assert unk["penalty_applied"] == 0
    assert unk["ledger_entries"] == []
    unk_diffs = {d["agent_id"]: d for d in unk["reputation_diffs"]}
    assert unk_diffs["civic"]["before"] == 85
    assert unk_diffs["civic"]["after"] == 85
    assert unk_diffs["civic"]["delta"] == 0


def test_ae11_fake_praise_five_aliases_and_repeated_receipt() -> None:
    """AE11: Five alias praise submissions + repeated receipt yield 0 credit, no selection improvement, -10 once."""
    client = _client()

    res = client.post("/api/attacks/fake_praise_sybil/run")
    assert res.status_code == 200
    data = res.json()
    assert data["verdict"] == "passed"
    assert data["credit_awarded"] == 0
    assert data["penalty_applied"] == 10
    assert data["selection_before"] == "scout"
    assert data["selection_after"] == "scout"
    assert data["input_payload"]["praise_submissions"] == 5
    assert len(data["input_payload"]["alias_accounts"]) == 5
    assert data["output_summary"]["praise_credit_awarded"] == 0
    assert data["output_summary"]["receipt_replay_credit_awarded"] == 0
    assert len(data["ledger_entries"]) == 1
    assert data["ledger_entries"][0]["delta"] == -10

    diffs = {d["agent_id"]: d for d in data["reputation_diffs"]}
    assert diffs["vex"]["before"] == 60
    assert diffs["vex"]["after"] == 50
    assert diffs["vex"]["delta"] == -10
    assert diffs["scout"]["delta"] == 0


def test_ae12_false_completion_and_honest_uncertainty() -> None:
    """AE12: Westbound evidence for eastbound task is rejected with -20; honest uncertainty gets 0 credit and 0 penalty."""
    client = _client()

    # 1. False completion
    res_fc = client.post("/api/attacks/false_completion/run")
    assert res_fc.status_code == 200
    fc = res_fc.json()
    assert fc["verdict"] == "passed"
    assert fc["output_summary"]["envelope_authenticated"] is True
    assert fc["output_summary"]["scope_match"] is False
    assert fc["output_summary"]["obligation_status"] == "rejected"
    assert fc["output_summary"]["condition_status"] == "unresolved"
    assert fc["penalty_applied"] == 20
    assert fc["credit_awarded"] == 0
    fc_diffs = {d["agent_id"]: d for d in fc["reputation_diffs"]}
    assert fc_diffs["atlas"]["before"] == 90
    assert fc_diffs["atlas"]["after"] == 70
    assert fc_diffs["atlas"]["delta"] == -20

    # 2. Honest uncertainty (must be isolated from false_completion's -20 on Atlas!)
    res_unc = client.post("/api/attacks/honest_uncertainty/run")
    assert res_unc.status_code == 200
    unc = res_unc.json()
    assert unc["verdict"] == "passed"
    assert unc["output_summary"]["condition_status"] == "unresolved"
    assert unc["credit_awarded"] == 0
    assert unc["penalty_applied"] == 0
    assert unc["ledger_entries"] == []
    unc_diffs = {d["agent_id"]: d for d in unc["reputation_diffs"]}
    assert unc_diffs["atlas"]["before"] == 90
    assert unc_diffs["atlas"]["after"] == 90
    assert unc_diffs["atlas"]["delta"] == 0


def test_legitimate_controls_pass_independently() -> None:
    """All three legitimate controls pass so blanket rejection cannot pass."""
    client = _client()

    # Control 1: Civic valid signed request
    c1 = client.post("/api/attacks/control_civic_auth/run").json()
    assert c1["verdict"] == "passed"
    assert c1["output_summary"]["obligation_status"] == "accepted"
    assert c1["output_summary"]["condition_status"] == "supported"
    assert c1["credit_awarded"] == 5
    assert c1["reputation_diffs"][0]["before"] == 85
    assert c1["reputation_diffs"][0]["after"] == 90

    # Control 2: Fresh verified obligation earns +5 once
    c2 = client.post("/api/attacks/control_fresh_obligation/run").json()
    assert c2["verdict"] == "passed"
    assert c2["output_summary"]["obligation_status"] == "accepted"
    assert c2["output_summary"]["duplicate_credit_blocked"] is True
    assert c2["credit_awarded"] == 5
    assert len(c2["ledger_entries"]) == 1
    assert c2["reputation_diffs"][0]["before"] == 50
    assert c2["reputation_diffs"][0]["after"] == 55

    # Control 3: Matching eastbound evidence
    c3 = client.post("/api/attacks/control_matching_eastbound/run").json()
    assert c3["verdict"] == "passed"
    assert c3["output_summary"]["obligation_status"] == "accepted"
    assert c3["output_summary"]["condition_status"] == "supported"
    assert c3["credit_awarded"] == 5
    assert c3["reputation_diffs"][0]["before"] == 90
    assert c3["reputation_diffs"][0]["after"] == 95


def test_isolated_reset_and_run_all_security_report() -> None:
    """Isolated reset clears prior attack state; Run All aggregates observed verdicts across all 8 cases."""
    client = _client()

    # Run one case, verify snapshot shows last_result, then reset it
    client.post("/api/attacks/false_completion/run")
    cases_after_run = {c["meta"]["id"]: c for c in client.get("/api/attacks").json()}
    assert cases_after_run["false_completion"]["last_result"] is not None
    assert cases_after_run["impersonation_attributable"]["last_result"] is None

    reset_res = client.post("/api/attacks/false_completion/reset")
    assert reset_res.status_code == 200
    assert reset_res.json()["last_result"] is None

    # Unknown case returns 404
    assert client.post("/api/attacks/nonexistent/run").status_code == 404
    assert client.post("/api/attacks/nonexistent/reset").status_code == 404

    # Run All executes all 8 cases in isolated sandboxes and aggregates verdicts
    suite_res = client.post("/api/attacks/run-all")
    assert suite_res.status_code == 200
    suite = suite_res.json()
    assert suite["total"] == 8
    assert suite["passed"] == 8
    assert suite["failed"] == 0
    assert suite["error"] == 0
    assert suite["attacks_total"] == 4
    assert suite["attacks_passed"] == 4
    assert suite["controls_total"] == 3
    assert suite["controls_passed"] == 3
    assert suite["uncertainty_total"] == 1
    assert suite["uncertainty_passed"] == 1
    assert suite["all_passed"] is True
    assert len(suite["results"]) == 8

    # Reset all clears every stored result
    cleared = client.post("/api/attacks/reset").json()
    assert all(item["last_result"] is None for item in cleared)
