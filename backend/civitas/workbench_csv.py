from __future__ import annotations

import csv
import io
import math
import re
import statistics
from datetime import datetime
from typing import Any

from backend.civitas.workbench_models import (
    AnomalyRecord,
    ChartSeries,
    ColumnSchema,
    CorrelationPair,
    CsvAnalysisRequest,
    CsvAnalysisResult,
    ExcludedRow,
    GroupStat,
    TrendPoint,
    TrendSummary,
)

# Fictional reference CSV dataset (zero real people or schools)
FICTIONAL_CSV_FIXTURE = """date,campus,route,on_time_rate,attendance_pct,delayed_buses,notes
2026-10-01,Northwood Elementary,R1,96.0,94.2,0,Clear morning
2026-10-02,Northwood Elementary,R1,95.5,93.8,1,Light fog
2026-10-03,Northwood Elementary,R1,94.0,93.1,1,Normal
2026-10-04,Northwood Elementary,R1,81.0,88.4,4,Bridge detour test
2026-10-05,Northwood Elementary,R1,95.2,94.0,0,Recovered
2026-10-01,Pinecrest Middle,R2,92.0,91.5,1,Normal
2026-10-02,Pinecrest Middle,R2,91.0,90.8,2,Minor signal delay
2026-10-03,Pinecrest Middle,R2,,89.9,2,Missing on-time rate
2026-10-04,Pinecrest Middle,R2,89.5,89.2,2,Construction lane
2026-10-05,Pinecrest Middle,R2,88.0,88.0,3,Heavy rain
2026-10-05,Pinecrest Middle,R2,88.0,88.0,3,Heavy rain
2026-10-01,Harborview High,R3,97.5,95.4,0,On schedule
2026-10-02,Harborview High,R3,97.0,95.1,0,On schedule
2026-10-03,Harborview High,R3,96.8,94.9,0,On schedule
2026-10-04,Harborview High,R3,96.2,94.5,1,Train crossing
2026-10-05,Harborview High,R3,96.0,94.3,1,Normal
"""

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$|^\d{4}/\d{2}/\d{2}$|^\d{2}/\d{2}/\d{4}$")
_BOOL_VALS = {"true", "false", "yes", "no"}


def _parse_float(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw) if math.isfinite(float(raw)) else None
    text = str(raw).strip().replace(",", "")
    if not text:
        return None
    try:
        val = float(text)
        return val if math.isfinite(val) else None
    except ValueError:
        return None


def _is_missing(raw: Any) -> bool:
    if raw is None:
        return True
    if isinstance(raw, str):
        return raw.strip() == "" or raw.strip().lower() in {"na", "n/a", "null", "none", "nan"}
    return False


def _infer_column_type(values: list[Any]) -> str:
    non_missing = [str(v).strip() for v in values if not _is_missing(v)]
    if not non_missing:
        return "empty"
    numeric_hits = sum(1 for v in non_missing if _parse_float(v) is not None)
    if numeric_hits == len(non_missing):
        return "numeric"
    bool_hits = sum(1 for v in non_missing if v.lower() in _BOOL_VALS)
    if bool_hits == len(non_missing):
        return "boolean"
    date_hits = sum(1 for v in non_missing if _DATE_RE.match(v))
    if date_hits == len(non_missing):
        return "date"
    return "categorical"


def _parse_date_key(raw: str) -> tuple[int, str]:
    text = raw.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y"):
        try:
            dt = datetime.strptime(text, fmt)
            return (0, dt.strftime("%Y-%m-%d"))
        except ValueError:
            continue
    return (1, text)


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 3 or n != len(ys):
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = sum((x - mx) ** 2 for x in xs)
    dy = sum((y - my) ** 2 for y in ys)
    if dx <= 0.0 or dy <= 0.0:
        return None
    return max(-1.0, min(1.0, num / math.sqrt(dx * dy)))


def _strength_label(r: float | None) -> str:
    if r is None:
        return "insufficient_observations"
    ar = abs(r)
    if ar >= 0.7:
        return "strong_positive" if r > 0 else "strong_negative"
    if ar >= 0.4:
        return "moderate_positive" if r > 0 else "moderate_negative"
    return "weak"


def _round(v: float | None, digits: int = 4) -> float | None:
    return None if v is None else round(float(v), digits)


def analyze_csv(req: CsvAnalysisRequest) -> CsvAnalysisResult:
    raw_text = (req.csv_text or "").strip()
    if not raw_text:
        return CsvAnalysisResult(
            status="error",
            errors=["CSV input is empty. Provide header row and at least one observation."],
            raw_row_count=0,
            cleaned_row_count=0,
            excluded_row_count=0,
            duplicate_row_count=0,
            total_missing_cells=0,
        )

    reader = csv.DictReader(io.StringIO(raw_text))
    if not reader.fieldnames:
        return CsvAnalysisResult(
            status="error",
            errors=["CSV header row is missing or unreadable."],
            raw_row_count=0,
            cleaned_row_count=0,
            excluded_row_count=0,
            duplicate_row_count=0,
            total_missing_cells=0,
        )

    columns = [str(c).strip() for c in reader.fieldnames if c is not None and str(c).strip()]
    if not columns:
        return CsvAnalysisResult(
            status="error",
            errors=["CSV contains no named columns."],
            raw_row_count=0,
            cleaned_row_count=0,
            excluded_row_count=0,
            duplicate_row_count=0,
            total_missing_cells=0,
        )

    raw_rows: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[str] = []
    for idx, row in enumerate(reader, start=1):
        normalized: dict[str, Any] = {}
        extra_keys = [k for k in row.keys() if k is None]
        if extra_keys:
            warnings.append(f"Row {idx} had extra unheadered column values which were ignored.")
        for col in columns:
            val = row.get(col)
            # Handle keys with whitespace around fieldnames in original DictReader
            if val is None:
                for orig_k, orig_v in row.items():
                    if orig_k is not None and str(orig_k).strip() == col:
                        val = orig_v
                        break
            normalized[col] = "" if val is None else str(val).strip()
        raw_rows.append(normalized)

    if not raw_rows:
        return CsvAnalysisResult(
            status="error",
            errors=["CSV has headers but zero data rows."],
            raw_row_count=0,
            cleaned_row_count=0,
            excluded_row_count=0,
            duplicate_row_count=0,
            total_missing_cells=0,
            schema_columns=[
                ColumnSchema(
                    name=c,
                    inferred_type="empty",
                    non_null_count=0,
                    missing_count=0,
                    missing_ratio=0.0,
                    unique_count=0,
                )
                for c in columns
            ],
            missing_by_column={c: 0 for c in columns},
        )

    # Validate explicitly requested columns
    for label, col_name in (
        ("group_by", req.group_by),
        ("metric_column", req.metric_column),
        ("time_column", req.time_column),
        ("x_column", req.x_column),
        ("y_column", req.y_column),
    ):
        if col_name and col_name not in columns:
            errors.append(
                f"Invalid {label} column '{col_name}'. Available columns: {', '.join(columns)}."
            )

    # Schema & missing values on raw dataset
    missing_by_column: dict[str, int] = {}
    schema_columns: list[ColumnSchema] = []
    for col in columns:
        vals = [r.get(col) for r in raw_rows]
        missing = sum(1 for v in vals if _is_missing(v))
        non_null_vals = [str(v).strip() for v in vals if not _is_missing(v)]
        inferred = _infer_column_type(vals)
        unique_vals = sorted(set(non_null_vals))
        missing_by_column[col] = missing
        schema_columns.append(
            ColumnSchema(
                name=col,
                inferred_type=inferred,  # type: ignore[arg-type]
                non_null_count=len(non_null_vals),
                missing_count=missing,
                missing_ratio=round(missing / len(raw_rows), 4),
                unique_count=len(unique_vals),
                sample_values=unique_vals[:4],
            )
        )

    total_missing_cells = sum(missing_by_column.values())
    numeric_cols = [s.name for s in schema_columns if s.inferred_type == "numeric"]
    date_cols = [s.name for s in schema_columns if s.inferred_type == "date"]
    cat_cols = [s.name for s in schema_columns if s.inferred_type == "categorical"]

    # Determine active columns (only fall back when caller did NOT specify an invalid column)
    active_metric = req.metric_column if (req.metric_column and req.metric_column in columns) else (
        numeric_cols[0] if (not req.metric_column and numeric_cols) else None
    )
    active_group = req.group_by if (req.group_by and req.group_by in columns) else (
        cat_cols[0] if (not req.group_by and cat_cols) else None
    )
    active_time = req.time_column if (req.time_column and req.time_column in columns) else (
        date_cols[0] if (not req.time_column and date_cols) else None
    )

    if active_metric and active_metric not in numeric_cols:
        # Check if it's numeric with a few missing/bad values
        parsed_count = sum(1 for r in raw_rows if _parse_float(r.get(active_metric)) is not None)
        if parsed_count == 0:
            errors.append(
                f"Metric column '{active_metric}' contains no numeric observations."
            )
            active_metric = None
        else:
            warnings.append(
                f"Metric column '{active_metric}' has mixed values; non-numeric entries will be excluded if drop_missing_metric is enabled."
            )

    # Row cleaning & exclusions
    seen_sigs: set[tuple[tuple[str, str], ...]] = set()
    cleaned_rows: list[dict[str, Any]] = []
    excluded_rows: list[ExcludedRow] = []
    duplicate_row_count = 0

    for idx, row in enumerate(raw_rows, start=1):
        reasons: list[str] = []
        if all(_is_missing(row.get(c)) for c in columns):
            reasons.append("empty_row")

        sig = tuple((c, str(row.get(c, "")).strip()) for c in columns)
        if sig in seen_sigs:
            duplicate_row_count += 1
            if req.drop_duplicates:
                reasons.append("duplicate_row")
        else:
            seen_sigs.add(sig)

        if active_metric and req.drop_missing_metric:
            raw_val = row.get(active_metric)
            if _is_missing(raw_val):
                reasons.append(f"missing_metric:{active_metric}")
            elif _parse_float(raw_val) is None:
                reasons.append(f"invalid_numeric:{active_metric}")

        if reasons:
            excluded_rows.append(ExcludedRow(row_number=idx, reasons=reasons, row=row))
        else:
            cleaned_row = dict(row)
            cleaned_row["_source_row"] = idx
            cleaned_rows.append(cleaned_row)

    # Build cleaned CSV text
    cleaned_buf = io.StringIO()
    writer = csv.DictWriter(cleaned_buf, fieldnames=columns)
    writer.writeheader()
    for cr in cleaned_rows:
        writer.writerow({c: cr.get(c, "") for c in columns})
    cleaned_csv = cleaned_buf.getvalue()

    # Numeric summary across all numeric columns on cleaned rows
    numeric_summary: dict[str, dict[str, float | int | None]] = {}
    for col in columns:
        vals = [v for cr in cleaned_rows if (v := _parse_float(cr.get(col))) is not None]
        if vals:
            numeric_summary[col] = {
                "count": len(vals),
                "sum": _round(sum(vals)),
                "mean": _round(statistics.fmean(vals)),
                "median": _round(statistics.median(vals)),
                "std": _round(statistics.stdev(vals)) if len(vals) >= 2 else None,
                "min": _round(min(vals)),
                "max": _round(max(vals)),
            }

    # Grouped statistics
    grouped_stats: list[GroupStat] = []
    if active_group and cleaned_rows:
        buckets: dict[str, list[dict[str, Any]]] = {}
        for cr in cleaned_rows:
            gval = str(cr.get(active_group, "")).strip() or "(missing)"
            buckets.setdefault(gval, []).append(cr)
        for gname in sorted(buckets.keys()):
            grows = buckets[gname]
            vals = (
                [v for r in grows if (v := _parse_float(r.get(active_metric))) is not None]
                if active_metric
                else []
            )
            missing_in_group = len(grows) - len(vals) if active_metric else 0
            grouped_stats.append(
                GroupStat(
                    group=gname,
                    count=len(grows),
                    missing_count=missing_in_group,
                    sum=_round(sum(vals)) if vals else None,
                    mean=_round(statistics.fmean(vals)) if vals else None,
                    median=_round(statistics.median(vals)) if vals else None,
                    std=_round(statistics.stdev(vals)) if len(vals) >= 2 else None,
                    min=_round(min(vals)) if vals else None,
                    max=_round(max(vals)) if vals else None,
                )
            )

    # Trend computation
    trend: TrendSummary | None = None
    if active_metric:
        series_buckets: dict[str, list[float]] = {}
        if active_time:
            for cr in cleaned_rows:
                tval = str(cr.get(active_time, "")).strip()
                mval = _parse_float(cr.get(active_metric))
                if tval and mval is not None:
                    series_buckets.setdefault(tval, []).append(mval)
            ordered_labels = sorted(series_buckets.keys(), key=_parse_date_key)
        else:
            for i, cr in enumerate(cleaned_rows, start=1):
                mval = _parse_float(cr.get(active_metric))
                if mval is not None:
                    series_buckets[f"Row {cr.get('_source_row', i)}"] = [mval]
            ordered_labels = list(series_buckets.keys())

        points: list[TrendPoint] = []
        prev_val: float | None = None
        for lbl in ordered_labels:
            bvals = series_buckets[lbl]
            mean_v = statistics.fmean(bvals)
            delta = None if prev_val is None else round(mean_v - prev_val, 4)
            points.append(
                TrendPoint(
                    label=lbl,
                    value=round(mean_v, 4),
                    count=len(bvals),
                    delta_from_prev=delta,
                )
            )
            prev_val = mean_v

        if len(points) < 2:
            warnings.append(
                f"Insufficient observations ({len(points)}) for trend slope on '{active_metric}'."
            )
            trend = TrendSummary(
                metric_column=active_metric,
                time_column=active_time,
                observation_count=len(points),
                direction="insufficient_observations",
                points=points,
                note="Need at least 2 distinct time/order observations to compute a linear trend.",
            )
        else:
            xs = [float(i) for i in range(len(points))]
            ys = [p.value for p in points]
            mx = statistics.fmean(xs)
            my = statistics.fmean(ys)
            denom = sum((x - mx) ** 2 for x in xs)
            slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom if denom > 0 else 0.0
            intercept = my - slope * mx
            ss_tot = sum((y - my) ** 2 for y in ys)
            ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys))
            r_sq = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0
            if abs(slope) < 1e-6:
                direction = "flat"
            elif slope > 0:
                direction = "increasing"
            else:
                direction = "decreasing"
            trend = TrendSummary(
                metric_column=active_metric,
                time_column=active_time,
                observation_count=len(points),
                slope=round(slope, 4),
                intercept=round(intercept, 4),
                r_squared=round(max(0.0, min(1.0, r_sq)), 4),
                direction=direction,  # type: ignore[arg-type]
                points=points,
                note=f"Ordinary least-squares fit over {len(points)} ordered points.",
            )

    # Correlations
    corr_numeric_cols = [c for c in columns if c in numeric_summary]
    correlations: list[CorrelationPair] = []
    correlation_matrix: dict[str, dict[str, float | None]] = {
        c: {d: (1.0 if c == d else None) for d in corr_numeric_cols} for c in corr_numeric_cols
    }

    if req.x_column and req.y_column and req.x_column in columns and req.y_column in columns:
        xs_pair: list[float] = []
        ys_pair: list[float] = []
        for cr in cleaned_rows:
            xv = _parse_float(cr.get(req.x_column))
            yv = _parse_float(cr.get(req.y_column))
            if xv is not None and yv is not None:
                xs_pair.append(xv)
                ys_pair.append(yv)
        r = _pearson(xs_pair, ys_pair)
        note = ""
        if r is None:
            note = (
                f"Need at least 3 paired non-missing observations with non-zero variance (got n={len(xs_pair)})."
            )
            warnings.append(note)
        correlations.append(
            CorrelationPair(
                x_column=req.x_column,
                y_column=req.y_column,
                n=len(xs_pair),
                pearson_r=_round(r),
                strength=_strength_label(r),  # type: ignore[arg-type]
                note=note,
            )
        )

    for i, c1 in enumerate(corr_numeric_cols):
        for c2 in corr_numeric_cols[i + 1 :]:
            xs_p: list[float] = []
            ys_p: list[float] = []
            for cr in cleaned_rows:
                xv = _parse_float(cr.get(c1))
                yv = _parse_float(cr.get(c2))
                if xv is not None and yv is not None:
                    xs_p.append(xv)
                    ys_p.append(yv)
            r = _pearson(xs_p, ys_p)
            correlation_matrix[c1][c2] = _round(r)
            correlation_matrix[c2][c1] = _round(r)
            if not (req.x_column and req.y_column and {c1, c2} == {req.x_column, req.y_column}):
                correlations.append(
                    CorrelationPair(
                        x_column=c1,
                        y_column=c2,
                        n=len(xs_p),
                        pearson_r=_round(r),
                        strength=_strength_label(r),  # type: ignore[arg-type]
                        note=""
                        if r is not None
                        else f"Insufficient paired variance/observations (n={len(xs_p)}).",
                    )
                )

    # Anomalies (Z-score + IQR on active metric)
    anomalies: list[AnomalyRecord] = []
    if active_metric:
        metric_entries: list[tuple[dict[str, Any], float]] = []
        for cr in cleaned_rows:
            v = _parse_float(cr.get(active_metric))
            if v is not None:
                metric_entries.append((cr, v))
        vals = [v for _, v in metric_entries]
        if len(vals) < 3:
            warnings.append(
                f"Insufficient observations ({len(vals)}) for anomaly detection on '{active_metric}'."
            )
        else:
            mean_v = statistics.fmean(vals)
            std_v = statistics.stdev(vals)
            sorted_vals = sorted(vals)
            q1 = sorted_vals[len(sorted_vals) // 4]
            q3 = sorted_vals[(3 * len(sorted_vals)) // 4]
            iqr = q3 - q1
            low_fence = q1 - 1.5 * iqr
            high_fence = q3 + 1.5 * iqr

            for cr, v in metric_entries:
                z = (v - mean_v) / std_v if std_v > 0 else 0.0
                z_flag = std_v > 0 and abs(z) >= req.anomaly_z_threshold
                iqr_flag = iqr > 0 and (v < low_fence or v > high_fence)
                if z_flag or iqr_flag:
                    method = (
                        "z_score_and_iqr"
                        if (z_flag and iqr_flag)
                        else ("z_score" if z_flag else "iqr")
                    )
                    parts = []
                    if z_flag:
                        parts.append(f"|z|={abs(z):.2f} >= {req.anomaly_z_threshold:.2f}")
                    if iqr_flag:
                        parts.append(f"outside IQR fence [{low_fence:.2f}, {high_fence:.2f}]")
                    anomalies.append(
                        AnomalyRecord(
                            row_number=int(cr.get("_source_row", 0)),
                            column=active_metric,
                            value=round(v, 4),
                            z_score=round(z, 4),
                            method=method,  # type: ignore[arg-type]
                            group=str(cr.get(active_group)) if active_group else None,
                            time_label=str(cr.get(active_time)) if active_time else None,
                            reason="; ".join(parts),
                            row={k: val for k, val in cr.items() if k != "_source_row"},
                        )
                    )

    # Charts (structured series for UI SVG rendering and artifact export)
    charts: list[ChartSeries] = []
    if trend and trend.points:
        charts.append(
            ChartSeries(
                chart_id="trend_line",
                chart_type="line",
                title=f"Trend of {trend.metric_column} over {trend.time_column or 'row order'}",
                x_label=trend.time_column or "order",
                y_label=trend.metric_column or "value",
                points=[{"x": p.label, "y": p.value, "count": p.count} for p in trend.points],
            )
        )
    if grouped_stats and active_metric:
        charts.append(
            ChartSeries(
                chart_id="group_mean_bar",
                chart_type="bar",
                title=f"Mean {active_metric} by {active_group}",
                x_label=active_group or "group",
                y_label=f"mean({active_metric})",
                points=[
                    {"x": g.group, "y": g.mean, "count": g.count}
                    for g in grouped_stats
                    if g.mean is not None
                ],
            )
        )
    if active_metric and cleaned_rows:
        mvals = [v for cr in cleaned_rows if (v := _parse_float(cr.get(active_metric))) is not None]
        if len(mvals) >= 2:
            lo, hi = min(mvals), max(mvals)
            bin_count = min(6, max(3, int(math.sqrt(len(mvals)))))
            if hi == lo:
                charts.append(
                    ChartSeries(
                        chart_id="metric_histogram",
                        chart_type="histogram",
                        title=f"Distribution of {active_metric}",
                        x_label=active_metric,
                        y_label="count",
                        points=[{"x": f"{lo:.2f}", "y": len(mvals)}],
                    )
                )
            else:
                width = (hi - lo) / bin_count
                bins = [0] * bin_count
                for v in mvals:
                    bi = min(bin_count - 1, int((v - lo) / width))
                    bins[bi] += 1
                charts.append(
                    ChartSeries(
                        chart_id="metric_histogram",
                        chart_type="histogram",
                        title=f"Distribution of {active_metric}",
                        x_label=active_metric,
                        y_label="count",
                        points=[
                            {
                                "x": f"{lo + i * width:.1f}–{lo + (i + 1) * width:.1f}",
                                "y": bins[i],
                            }
                            for i in range(bin_count)
                        ],
                    )
                )

    scatter_x = req.x_column if (req.x_column and req.x_column in columns) else (
        corr_numeric_cols[0] if len(corr_numeric_cols) >= 2 else None
    )
    scatter_y = req.y_column if (req.y_column and req.y_column in columns) else (
        corr_numeric_cols[1] if len(corr_numeric_cols) >= 2 else None
    )
    if scatter_x and scatter_y and scatter_x != scatter_y:
        spoints = []
        for cr in cleaned_rows:
            xv = _parse_float(cr.get(scatter_x))
            yv = _parse_float(cr.get(scatter_y))
            if xv is not None and yv is not None:
                spoints.append(
                    {
                        "x": xv,
                        "y": yv,
                        "label": str(cr.get(active_group) or f"row {cr.get('_source_row')}"),
                    }
                )
        if spoints:
            charts.append(
                ChartSeries(
                    chart_id="scatter_xy",
                    chart_type="scatter",
                    title=f"{scatter_x} vs {scatter_y}",
                    x_label=scatter_x,
                    y_label=scatter_y,
                    points=spoints,
                )
            )

    status: str = "ok"
    if errors and not cleaned_rows:
        status = "error"
    elif errors or warnings:
        status = "partial"

    public_cleaned = [{k: v for k, v in r.items() if k != "_source_row"} for r in cleaned_rows]

    return CsvAnalysisResult(
        status=status,  # type: ignore[arg-type]
        errors=errors,
        warnings=warnings,
        raw_row_count=len(raw_rows),
        cleaned_row_count=len(public_cleaned),
        excluded_row_count=len(excluded_rows),
        duplicate_row_count=duplicate_row_count,
        total_missing_cells=total_missing_cells,
        schema_columns=schema_columns,
        missing_by_column=missing_by_column,
        excluded_rows=excluded_rows,
        cleaned_rows=public_cleaned,
        cleaned_csv=cleaned_csv,
        numeric_summary=numeric_summary,
        grouped_stats=grouped_stats,
        active_group_by=active_group,
        active_metric_column=active_metric,
        trend=trend,
        correlations=correlations,
        correlation_matrix=correlation_matrix,
        anomalies=anomalies,
        charts=charts,
    )
