from __future__ import annotations

import csv
import hashlib
import io
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.civitas.workbench_models import (
    ArtifactDescriptor,
    ExpectationCheck,
    ExpectationVerifyResult,
    ReportComparison,
    ReportDiffItem,
    RoutingResult,
    ToolDomain,
    WorkbenchReport,
    WorkbenchReportSummary,
)
from backend.civitas.workbench_routing import render_route_svg


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical_hash(data: Any) -> str:
    encoded = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _resolve_path(obj: Any, path: str) -> tuple[bool, Any]:
    """Resolve dot-notation paths including list indices, e.g. 'trend.slope' or 'grouped_stats.0.mean'."""
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict):
            if part in cur:
                cur = cur[part]
            else:
                return False, None
        elif isinstance(cur, list):
            try:
                idx = int(part)
            except ValueError:
                return False, None
            if 0 <= idx < len(cur):
                cur = cur[idx]
            else:
                return False, None
        else:
            return False, None
    return True, cur


def _flatten_summary_metrics(domain: ToolDomain, output: dict[str, Any]) -> dict[str, Any]:
    if domain == "csv":
        trend = output.get("trend") or {}
        corrs = output.get("correlations") or []
        return {
            "status": output.get("status"),
            "raw_row_count": output.get("raw_row_count"),
            "cleaned_row_count": output.get("cleaned_row_count"),
            "excluded_row_count": output.get("excluded_row_count"),
            "total_missing_cells": output.get("total_missing_cells"),
            "anomaly_count": len(output.get("anomalies") or []),
            "trend.slope": trend.get("slope"),
            "trend.direction": trend.get("direction"),
            "primary_correlation.pearson_r": corrs[0].get("pearson_r") if corrs else None,
        }
    if domain == "docs":
        counts = output.get("counts") or {}
        return {
            "status": output.get("status"),
            "document_count": output.get("document_count"),
            "pdf_document_count": output.get("pdf_document_count"),
            "passage_count": output.get("passage_count"),
            "search_hit_count": len(output.get("search_hits") or []),
            "contradiction_count": len(output.get("contradictions") or []),
            "claims.supported": counts.get("supported", 0),
            "claims.contradicted": counts.get("contradicted", 0),
            "claims.uncertain": counts.get("uncertain", 0),
            "claims.unsupported": counts.get("unsupported", 0),
        }
    best = output.get("best_eligible_route") or {}
    ref_cmp = output.get("reference_comparison") or {}
    return {
        "status": output.get("status"),
        "vehicle_type": output.get("vehicle_type"),
        "best_route.total_minutes": best.get("total_minutes"),
        "best_route.path": " -> ".join(best.get("path") or []) if best else None,
        "best_route.eta_clock": best.get("eta_clock"),
        "eligible_route_count": len(output.get("alternative_routes") or []),
        "ineligible_route_count": len(output.get("ineligible_routes") or []),
        "ineligible_edge_count": len(output.get("ineligible_edges") or []),
        "reference_comparison.status": ref_cmp.get("status"),
        "reference_comparison.delta_minutes": ref_cmp.get("delta_minutes"),
    }


def _render_markdown(report: WorkbenchReport) -> str:
    lines = [
        f"# Civitas Workbench Report — {report.tool_domain.upper()} v{report.version}",
        "",
        f"- **Report ID**: `{report.report_id}`",
        f"- **Series ID**: `{report.series_id}`",
        f"- **Input Label**: {report.input_label}",
        f"- **Created At**: `{report.created_at}`",
        f"- **Engine Version**: `{report.engine_version}`",
        f"- **Input SHA-256**: `{report.input_hash}`",
        f"- **Output SHA-256**: `{report.output_hash}`",
        f"- **Parent Report**: `{report.parent_report_id or 'none'}`",
        "",
        "## Summary",
        "",
        report.summary,
        "",
        "## Key Metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
    ]
    metrics = _flatten_summary_metrics(report.tool_domain, report.output)
    for k, v in metrics.items():
        lines.append(f"| `{k}` | `{v}` |")

    lines.extend(["", "## Reproducibility", "", report.reproducibility_note, ""])
    return "\n".join(lines)


def _build_artifacts_map(report: WorkbenchReport) -> dict[str, tuple[str, bytes]]:
    artifacts: dict[str, tuple[str, bytes]] = {}

    report_payload = {
        "report_id": report.report_id,
        "series_id": report.series_id,
        "version": report.version,
        "tool_domain": report.tool_domain,
        "input_label": report.input_label,
        "engine_version": report.engine_version,
        "created_at": report.created_at,
        "parent_report_id": report.parent_report_id,
        "input_hash": report.input_hash,
        "output_hash": report.output_hash,
        "summary": report.summary,
        "inputs": report.inputs,
        "output": report.output,
        "reproducibility_note": report.reproducibility_note,
    }
    artifacts["report.json"] = (
        "application/json",
        json.dumps(report_payload, indent=2, ensure_ascii=False).encode("utf-8"),
    )
    artifacts["report.md"] = ("text/markdown; charset=utf-8", _render_markdown(report).encode("utf-8"))

    if report.tool_domain == "csv":
        cleaned_csv = str(report.output.get("cleaned_csv") or "")
        artifacts["cleaned.csv"] = ("text/csv; charset=utf-8", cleaned_csv.encode("utf-8"))
    elif report.tool_domain == "docs":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["claim_id", "origin", "status", "source_reference", "text", "evidence_refs"])
        for c in report.output.get("claims") or []:
            refs = "; ".join(f"{e.get('reference')} ({e.get('relation')})" for e in c.get("evidence") or [])
            writer.writerow(
                [
                    c.get("claim_id", ""),
                    c.get("origin", ""),
                    c.get("status", ""),
                    c.get("source_reference") or "",
                    c.get("text", ""),
                    refs,
                ]
            )
        artifacts["claims.csv"] = ("text/csv; charset=utf-8", buf.getvalue().encode("utf-8"))
    elif report.tool_domain == "routing":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "eligible",
                "rank",
                "total_minutes",
                "total_distance_km",
                "eta_clock",
                "meets_deadline",
                "path",
                "ineligibility_reasons",
            ]
        )
        for group_key in ("alternative_routes", "ineligible_routes"):
            for r in report.output.get(group_key) or []:
                writer.writerow(
                    [
                        r.get("eligible"),
                        r.get("rank"),
                        r.get("total_minutes"),
                        r.get("total_distance_km"),
                        r.get("eta_clock"),
                        r.get("meets_deadline"),
                        " -> ".join(r.get("path") or []),
                        "; ".join(r.get("ineligibility_reasons") or []),
                    ]
                )
        artifacts["routes.csv"] = ("text/csv; charset=utf-8", buf.getvalue().encode("utf-8"))
        try:
            rr = RoutingResult.model_validate(report.output)
            artifacts["route_map.svg"] = ("image/svg+xml; charset=utf-8", render_route_svg(rr).encode("utf-8"))
        except Exception:
            pass

    return artifacts


class WorkbenchStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS civitas_workbench_reports (
                    report_id TEXT PRIMARY KEY,
                    series_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    tool_domain TEXT NOT NULL,
                    input_label TEXT NOT NULL,
                    engine_version TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    parent_report_id TEXT,
                    input_hash TEXT NOT NULL,
                    output_hash TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    inputs_json TEXT NOT NULL,
                    output_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_wb_reports_domain ON civitas_workbench_reports(tool_domain, created_at DESC)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_wb_reports_series ON civitas_workbench_reports(series_id, version DESC)"
            )
            conn.commit()

    def _attach_artifacts(self, report: WorkbenchReport) -> WorkbenchReport:
        amap = _build_artifacts_map(report)
        report.artifacts = [
            ArtifactDescriptor(
                name=name,
                content_type=ctype,
                size_bytes=len(content),
                sha256=_sha256_bytes(content),
                download_url=f"/api/civitas/workbench/reports/{report.report_id}/artifacts/{name}",
            )
            for name, (ctype, content) in amap.items()
        ]
        return report

    def save_report(
        self,
        *,
        tool_domain: ToolDomain,
        input_label: str,
        inputs: dict[str, Any],
        output: dict[str, Any],
        summary: str,
        series_id: str | None = None,
    ) -> WorkbenchReport:
        resolved_series = series_id.strip() if series_id and series_id.strip() else f"{tool_domain}-{uuid.uuid4().hex[:8]}"
        with self._connect() as conn:
            prev = conn.execute(
                """
                SELECT report_id, version FROM civitas_workbench_reports
                WHERE series_id = ? ORDER BY version DESC LIMIT 1
                """,
                (resolved_series,),
            ).fetchone()
            version = (int(prev["version"]) + 1) if prev else 1
            parent_id = str(prev["report_id"]) if prev else None

            report_id = f"WBR-{tool_domain.upper()}-{uuid.uuid4().hex[:10]}"
            created_at = _utc_now()
            input_hash = _canonical_hash(inputs)
            output_hash = _canonical_hash(output)

            conn.execute(
                """
                INSERT INTO civitas_workbench_reports (
                    report_id, series_id, version, tool_domain, input_label,
                    engine_version, created_at, parent_report_id,
                    input_hash, output_hash, summary, inputs_json, output_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id,
                    resolved_series,
                    version,
                    tool_domain,
                    input_label,
                    "1.0.0",
                    created_at,
                    parent_id,
                    input_hash,
                    output_hash,
                    summary,
                    json.dumps(inputs, ensure_ascii=False),
                    json.dumps(output, ensure_ascii=False),
                ),
            )
            conn.commit()

        report = WorkbenchReport(
            report_id=report_id,
            series_id=resolved_series,
            version=version,
            tool_domain=tool_domain,
            input_label=input_label,
            created_at=created_at,
            parent_report_id=parent_id,
            input_hash=input_hash,
            output_hash=output_hash,
            summary=summary,
            inputs=inputs,
            output=output,
        )
        return self._attach_artifacts(report)

    def get_report(self, report_id: str) -> WorkbenchReport | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM civitas_workbench_reports WHERE report_id = ?",
                (report_id,),
            ).fetchone()
        if row is None:
            return None
        report = WorkbenchReport(
            report_id=row["report_id"],
            series_id=row["series_id"],
            version=int(row["version"]),
            tool_domain=row["tool_domain"],
            input_label=row["input_label"],
            engine_version=row["engine_version"],
            created_at=row["created_at"],
            parent_report_id=row["parent_report_id"],
            input_hash=row["input_hash"],
            output_hash=row["output_hash"],
            summary=row["summary"],
            inputs=json.loads(row["inputs_json"]),
            output=json.loads(row["output_json"]),
        )
        return self._attach_artifacts(report)

    def list_reports(
        self,
        *,
        domain: ToolDomain | None = None,
        series_id: str | None = None,
        limit: int = 50,
    ) -> list[WorkbenchReportSummary]:
        clauses: list[str] = []
        params: list[Any] = []
        if domain:
            clauses.append("tool_domain = ?")
            params.append(domain)
        if series_id:
            clauses.append("series_id = ?")
            params.append(series_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT report_id, series_id, version, tool_domain, input_label,
                       created_at, input_hash, output_hash, summary, parent_report_id
                FROM civitas_workbench_reports
                {where}
                ORDER BY created_at DESC, version DESC
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        out: list[WorkbenchReportSummary] = []
        for r in rows:
            dom = r["tool_domain"]
            acount = 4 if dom == "routing" else 3
            out.append(
                WorkbenchReportSummary(
                    report_id=r["report_id"],
                    series_id=r["series_id"],
                    version=int(r["version"]),
                    tool_domain=dom,
                    input_label=r["input_label"],
                    created_at=r["created_at"],
                    input_hash=r["input_hash"],
                    output_hash=r["output_hash"],
                    summary=r["summary"],
                    parent_report_id=r["parent_report_id"],
                    artifact_count=acount,
                )
            )
        return out

    def get_artifact(self, report_id: str, artifact_name: str) -> tuple[str, bytes] | None:
        report = self.get_report(report_id)
        if report is None:
            return None
        amap = _build_artifacts_map(report)
        return amap.get(artifact_name)

    def compare_reports(self, left_id: str, right_id: str) -> ReportComparison:
        left = self.get_report(left_id)
        right = self.get_report(right_id)
        if left is None:
            raise KeyError(f"Report '{left_id}' not found.")
        if right is None:
            raise KeyError(f"Report '{right_id}' not found.")
        if left.tool_domain != right.tool_domain:
            raise ValueError(
                f"Cannot compare reports across different domains ({left.tool_domain} vs {right.tool_domain})."
            )

        left_m = _flatten_summary_metrics(left.tool_domain, left.output)
        right_m = _flatten_summary_metrics(right.tool_domain, right.output)
        diffs: list[ReportDiffItem] = []
        for key in sorted(set(left_m) | set(right_m)):
            lv = left_m.get(key)
            rv = right_m.get(key)
            if lv == rv:
                continue
            delta: float | None = None
            if isinstance(lv, (int, float)) and isinstance(rv, (int, float)) and not isinstance(lv, bool) and not isinstance(rv, bool):
                delta = round(float(rv) - float(lv), 4)
            kind = "added" if key not in left_m else ("removed" if key not in right_m else "changed")
            diffs.append(
                ReportDiffItem(
                    path=key,
                    left_value=lv,
                    right_value=rv,
                    delta=delta,
                    kind=kind,  # type: ignore[arg-type]
                )
            )

        inputs_identical = left.input_hash == right.input_hash
        outputs_identical = left.output_hash == right.output_hash
        summary = (
            "Inputs and outputs are byte-for-byte identical."
            if (inputs_identical and outputs_identical)
            else f"{len(diffs)} key metric difference(s) between v{left.version} ({left.report_id}) and v{right.version} ({right.report_id})."
        )
        return ReportComparison(
            left_report_id=left.report_id,
            right_report_id=right.report_id,
            tool_domain=left.tool_domain,
            inputs_identical=inputs_identical,
            outputs_identical=outputs_identical,
            left_input_hash=left.input_hash,
            right_input_hash=right.input_hash,
            left_output_hash=left.output_hash,
            right_output_hash=right.output_hash,
            differences=diffs,
            summary=summary,
        )

    def verify_expectations(
        self,
        report_id: str,
        expectations: dict[str, Any],
        tolerance: float = 1e-4,
    ) -> ExpectationVerifyResult:
        report = self.get_report(report_id)
        if report is None:
            raise KeyError(f"Report '{report_id}' not found.")

        checks: list[ExpectationCheck] = []
        for path, expected in expectations.items():
            found, actual = _resolve_summary_or_output(report.tool_domain, report.output, path)
            if not found:
                checks.append(
                    ExpectationCheck(
                        path=path,
                        expected=expected,
                        actual=None,
                        passed=False,
                        note=f"Path '{path}' not found in report output.",
                    )
                )
                continue
            delta: float | None = None
            if (
                isinstance(expected, (int, float))
                and isinstance(actual, (int, float))
                and not isinstance(expected, bool)
                and not isinstance(actual, bool)
            ):
                delta = round(float(actual) - float(expected), 6)
                passed = abs(delta) <= tolerance
                checks.append(
                    ExpectationCheck(
                        path=path,
                        expected=expected,
                        actual=actual,
                        passed=passed,
                        tolerance=tolerance,
                        delta=delta,
                        note="Within tolerance." if passed else f"Delta {delta} exceeds tolerance {tolerance}.",
                    )
                )
            else:
                passed = actual == expected
                checks.append(
                    ExpectationCheck(
                        path=path,
                        expected=expected,
                        actual=actual,
                        passed=passed,
                        note="Exact match." if passed else "Mismatch.",
                    )
                )

        passed_count = sum(1 for c in checks if c.passed)
        failed_count = len(checks) - passed_count
        return ExpectationVerifyResult(
            report_id=report.report_id,
            tool_domain=report.tool_domain,
            all_passed=failed_count == 0,
            passed_count=passed_count,
            failed_count=failed_count,
            checks=checks,
        )


def _resolve_summary_or_output(domain: ToolDomain, output: dict[str, Any], path: str) -> tuple[bool, Any]:
    flat = _flatten_summary_metrics(domain, output)
    if path in flat:
        return True, flat[path]
    return _resolve_path(output, path)
