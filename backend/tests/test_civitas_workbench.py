from __future__ import annotations

import base64
import hashlib
import math
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.civitas.workbench_docs import build_fictional_pdf_bytes, extract_pdf_pages
from backend.civitas.workbench_routing import get_reference_graph


def _make_client(tmp_path: Path) -> TestClient:
    db = tmp_path / "workbench_test.db"
    return TestClient(create_app(db_path=str(db)))


def test_fixtures_endpoint_returns_three_domains(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    res = client.get("/api/civitas/workbench/fixtures")
    assert res.status_code == 200
    body = res.json()
    assert set(body.keys()) == {"csv", "docs", "routing"}
    assert "on_time_rate" in body["csv"]["csv_text"]
    assert any(d["kind"] == "pdf_base64" for d in body["docs"]["documents"])
    assert len(body["routing"]["graph"]["edges"]) >= 6


def test_csv_analysis_full_pipeline_and_independent_expectation(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    csv_text = "\n".join(
        [
            "date,campus,score,hours",
            "2026-10-01,Alpha,10,1",
            "2026-10-02,Alpha,20,2",
            "2026-10-03,Alpha,30,3",
            "2026-10-04,Alpha,40,4",
            "2026-10-04,Alpha,40,4",  # duplicate
            "2026-10-05,Beta,,5",  # missing metric
            "2026-10-06,Beta,60,6",
        ]
    )
    res = client.post(
        "/api/civitas/workbench/csv/analyze",
        json={
            "csv_text": csv_text,
            "input_label": "Hand-Derived Linear Test",
            "series_id": "csv-series-1",
            "group_by": "campus",
            "metric_column": "score",
            "time_column": "date",
            "x_column": "score",
            "y_column": "hours",
        },
    )
    assert res.status_code == 200
    data = res.json()
    out = data["result"]
    rep = data["report"]

    assert out["status"] == "ok"
    assert out["raw_row_count"] == 7
    assert out["cleaned_row_count"] == 5
    assert out["excluded_row_count"] == 2
    assert out["duplicate_row_count"] == 1
    assert out["total_missing_cells"] == 1
    assert out["missing_by_column"]["score"] == 1
    assert "score" in out["cleaned_csv"]
    assert len(out["cleaned_csv"].strip().splitlines()) == 6  # header + 5 cleaned rows

    # Independently derived values:
    # Alpha scores = [10,20,30,40] -> mean 25.0, sum 100.0
    # Beta scores = [60] -> mean 60.0
    alpha = next(g for g in out["grouped_stats"] if g["group"] == "Alpha")
    assert math.isclose(alpha["mean"], 25.0)
    assert math.isclose(alpha["sum"], 100.0)
    assert math.isclose(alpha["median"], 25.0)

    # Perfect linear correlation between score and hours (r = 1.0)
    pair = out["correlations"][0]
    assert math.isclose(pair["pearson_r"], 1.0, abs_tol=1e-4)
    assert pair["strength"] == "strong_positive"
    assert out["trend"]["direction"] == "increasing"
    assert len(out["charts"]) >= 3

    # Verify via expectation endpoint
    vr = client.post(
        "/api/civitas/workbench/verify-expectation",
        json={
            "report_id": rep["report_id"],
            "expectations": {
                "cleaned_row_count": 5,
                "excluded_row_count": 2,
                "primary_correlation.pearson_r": 1.0,
                "grouped_stats.0.mean": 25.0,
            },
        },
    )
    assert vr.status_code == 200
    vbody = vr.json()
    assert vbody["all_passed"] is True
    assert vbody["passed_count"] == 4

    # Artifact download check & SHA-256 verification
    art_desc = next(a for a in rep["artifacts"] if a["name"] == "cleaned.csv")
    dl = client.get(art_desc["download_url"])
    assert dl.status_code == 200
    assert "attachment;" in dl.headers["content-disposition"]
    assert hashlib.sha256(dl.content).hexdigest() == art_desc["sha256"]


def test_csv_handles_invalid_columns_insufficient_obs_and_anomalies(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    # Invalid columns + insufficient observations
    res = client.post(
        "/api/civitas/workbench/csv/analyze",
        json={
            "csv_text": "date,val\n2026-10-01,12\n",
            "group_by": "nonexistent_group",
            "metric_column": "val",
            "time_column": "date",
        },
    )
    assert res.status_code == 200
    out = res.json()["result"]
    assert out["status"] == "partial"
    assert any("nonexistent_group" in e for e in out["errors"])
    assert out["trend"]["direction"] == "insufficient_observations"

    # Anomaly detection with clear outlier
    anom_rows = ["date,campus,metric"]
    for i in range(1, 10):
        anom_rows.append(f"2026-10-{i:02d},West,100")
    anom_rows.append("2026-10-10,West,250")  # stark outlier
    res2 = client.post(
        "/api/civitas/workbench/csv/analyze",
        json={
            "csv_text": "\n".join(anom_rows),
            "metric_column": "metric",
            "group_by": "campus",
            "time_column": "date",
        },
    )
    assert res2.status_code == 200
    anomalies = res2.json()["result"]["anomalies"]
    assert len(anomalies) == 1
    assert anomalies[0]["value"] == 250.0


def test_csv_versioning_and_report_comparison_diff(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    r1 = client.post(
        "/api/civitas/workbench/csv/analyze",
        json={
            "csv_text": "date,val\n2026-10-01,10\n2026-10-02,20\n2026-10-03,30\n",
            "series_id": "diff-series",
            "metric_column": "val",
        },
    ).json()["report"]
    r2 = client.post(
        "/api/civitas/workbench/csv/analyze",
        json={
            "csv_text": "date,val\n2026-10-01,10\n2026-10-02,20\n2026-10-03,50\n",
            "series_id": "diff-series",
            "metric_column": "val",
        },
    ).json()["report"]
    assert r1["version"] == 1
    assert r2["version"] == 2
    assert r2["parent_report_id"] == r1["report_id"]
    assert r1["input_hash"] != r2["input_hash"]
    assert r1["output_hash"] != r2["output_hash"]

    cmp = client.get(
        f"/api/civitas/workbench/reports/compare?left_id={r1['report_id']}&right_id={r2['report_id']}"
    )
    assert cmp.status_code == 200
    cbody = cmp.json()
    assert cbody["inputs_identical"] is False
    assert cbody["outputs_identical"] is False
    slope_diff = next(d for d in cbody["differences"] if d["path"] == "trend.slope")
    # slope went from 10.0 to 20.0 -> delta +10.0
    assert math.isclose(slope_diff["delta"], 10.0, abs_tol=1e-4)


def test_pdf_extraction_claim_grounding_and_contradictions(tmp_path: Path) -> None:
    pdf_bytes = build_fictional_pdf_bytes(
        "Fictional Policy",
        [
            "Riverside Bridge is cleared for school buses from 07:45 to 08:30.",
            "Pending inspection: North Approach may require a 25 km/h speed limit.",
        ],
    )
    pages = extract_pdf_pages(pdf_bytes)
    assert len(pages) == 2
    assert pages[0][0] == 1 and "cleared" in pages[0][1]
    assert pages[1][0] == 2 and "25 km/h" in pages[1][1]

    client = _make_client(tmp_path)
    res = client.post(
        "/api/civitas/workbench/docs/analyze",
        json={
            "query": "Riverside Bridge school buses",
            "documents": [
                {
                    "doc_id": "PDF-1",
                    "title": "Bulletin",
                    "kind": "pdf_base64",
                    "content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
                },
                {
                    "doc_id": "TXT-2",
                    "title": "Closure Memo",
                    "kind": "text",
                    "text": "Riverside Bridge is closed to school buses from 08:00 to 08:20.\n\nDepot parking holds 18 vans.",
                },
            ],
            "claims_to_check": [
                "Riverside Bridge is cleared for school buses from 07:45 to 08:30.",
                "Depot parking holds 18 vans.",
                "North Approach may require a 25 km/h speed limit.",
                "Submarine ferries operate on Pinecrest Lake.",
            ],
        },
    )
    assert res.status_code == 200
    body = res.json()
    out = body["result"]
    assert out["pdf_document_count"] == 1
    assert any("PDF-1 p.1" in h["reference"] for h in out["search_hits"])
    assert len(out["contradictions"]) >= 1

    statuses = {c["text"]: c["status"] for c in out["claims"]}
    assert statuses["Riverside Bridge is cleared for school buses from 07:45 to 08:30."] == "contradicted"
    assert statuses["Depot parking holds 18 vans."] == "supported"
    assert statuses["North Approach may require a 25 km/h speed limit."] == "uncertain"
    assert statuses["Submarine ferries operate on Pinecrest Lake."] == "unsupported"

    # Claims CSV artifact download
    rep = body["report"]
    dl = client.get(f"/api/civitas/workbench/reports/{rep['report_id']}/artifacts/claims.csv")
    assert dl.status_code == 200
    assert "contradicted" in dl.text

    # Invalid PDF reports explicit error
    bad = client.post(
        "/api/civitas/workbench/docs/analyze",
        json={
            "query": "test",
            "documents": [
                {
                    "doc_id": "BAD-PDF",
                    "title": "Broken",
                    "kind": "pdf_base64",
                    "content_base64": base64.b64encode(b"not a pdf file").decode("ascii"),
                }
            ],
        },
    )
    assert bad.status_code == 200
    assert bad.json()["result"]["status"] == "error"
    assert len(bad.json()["result"]["errors"]) >= 1


def test_routing_constraints_reference_preservation_and_svg_artifact(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    ref_graph = get_reference_graph().model_dump()

    # Baseline bus route: Depot -> Oakridge -> RiversideBridge -> School = 8 + 6 + 5 = 19 min
    base_res = client.post(
        "/api/civitas/workbench/routing/compute",
        json={
            "graph": ref_graph,
            "start": "Depot",
            "goal": "School",
            "vehicle_type": "bus",
            "departure_minute": 480,
            "deadline_minute": 510,
            "series_id": "route-test",
        },
    )
    assert base_res.status_code == 200
    b_out = base_res.json()["result"]
    assert b_out["status"] == "ok"
    assert math.isclose(b_out["best_eligible_route"]["total_minutes"], 19.0)
    assert b_out["best_eligible_route"]["path"] == ["Depot", "Oakridge", "RiversideBridge", "School"]
    assert b_out["reference_comparison"]["status"] == "unchanged"
    # Canal footpath (E7) should be explained as vehicle_restricted for bus
    assert any(ie["edge_id"] == "E7" and ie["reason_code"] == "vehicle_restricted" for ie in b_out["ineligible_edges"])

    # Edit graph: close Riverside Bridge (E2). Bus must reroute via CentralStop -> NorthLoop (8+9+7+6 = 30 min)
    edited = get_reference_graph().model_dump()
    for e in edited["edges"]:
        if e["id"] == "E2":
            e["closed"] = True
            e["closure_reason"] = "Guardrail inspection"
    ed_res = client.post(
        "/api/civitas/workbench/routing/compute",
        json={
            "graph": edited,
            "start": "Depot",
            "goal": "School",
            "vehicle_type": "bus",
            "departure_minute": 480,
            "deadline_minute": 510,
            "series_id": "route-test",
        },
    )
    assert ed_res.status_code == 200
    e_out = ed_res.json()["result"]
    e_rep = ed_res.json()["report"]
    assert e_out["best_eligible_route"]["path"] == ["Depot", "Oakridge", "CentralStop", "NorthLoop", "School"]
    assert math.isclose(e_out["best_eligible_route"]["total_minutes"], 30.0)
    assert e_out["reference_comparison"]["status"] == "rerouted"
    assert math.isclose(e_out["reference_comparison"]["reference_best_minutes"], 19.0)
    assert math.isclose(e_out["reference_comparison"]["delta_minutes"], 11.0)
    assert any(ie["edge_id"] == "E2" and ie["reason_code"] == "edge_closed" for ie in e_out["ineligible_edges"])

    # Tight deadline makes 30-min route ineligible
    tight = client.post(
        "/api/civitas/workbench/routing/compute",
        json={
            "graph": edited,
            "start": "Depot",
            "goal": "School",
            "vehicle_type": "bus",
            "departure_minute": 480,
            "deadline_minute": 500,
        },
    ).json()["result"]
    assert tight["status"] == "no_eligible_route"
    assert any("deadline" in r.lower() for ir in tight["ineligible_routes"] for r in ir["ineligibility_reasons"])

    # SVG and CSV artifacts download cleanly
    svg_dl = client.get(f"/api/civitas/workbench/reports/{e_rep['report_id']}/artifacts/route_map.svg")
    assert svg_dl.status_code == 200
    assert "<svg" in svg_dl.text
    csv_dl = client.get(f"/api/civitas/workbench/reports/{e_rep['report_id']}/artifacts/routes.csv")
    assert csv_dl.status_code == 200
    assert "CentralStop" in csv_dl.text
