from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Sequence

from backend.civitas.service import CivitasService
from backend.civitas.store import CivitasStore
from backend.domain.attacks import AttackLabEngine
from backend.domain.comparison import ComparisonEngine
from backend.domain.engine import InvestigationEngine


def _print_normal_run(args: argparse.Namespace) -> int:
    engine = InvestigationEngine()
    state = engine.create_run(
        scenario_id=args.scenario,
        arrival_cutoff=args.cutoff,
        inquiry_budget=args.budget,
    )
    final = engine.execute_run(state.run_id)
    evaluation = engine.evaluate_run(state.run_id)

    if args.json:
        payload = {
            "run": final.model_dump(),
            "evaluation": evaluation.model_dump(),
        }
        print(json.dumps(payload, indent=2))
        return 0

    rec = final.recommendation
    prov = final.provenance
    print(f"=== Three Witnesses — Keyless Judge CLI ({final.scenario_name}) ===")
    print(f"Run ID          : {final.run_id}")
    print(f"Status          : {final.status.value}")
    print(f"Cutoff / Budget : {final.arrival_cutoff} / {final.inquiries_used} of {final.inquiry_budget} inquiries used")
    if prov:
        print(
            f"Provenance      : {prov.total_reports} reports -> {prov.distinct_origins} distinct origins "
            f"({prov.qualifying_observations} qualifying observations)"
        )
    if final.obligations:
        ob = final.obligations[0]
        print(f"Recruited       : {ob.provider_id} ({ob.kind} on {ob.segment}, status={ob.status.value})")
    if rec:
        route_txt = f"{rec.route_name} (ETA {rec.predicted_eta})" if rec.route_name else "Escalate"
        print(f"Disposition     : {rec.disposition.upper()} -> {route_txt}")
        print(f"Summary         : {rec.summary}")
    if final.ledger:
        changes = ", ".join(f"{e.agent_id} {e.delta:+d} ({e.before}->{e.after})" for e in final.ledger)
        print(f"Standing ledger : {changes}")
    print(
        f"Evaluation      : policy_compliant={evaluation.policy_compliant}, "
        f"factually_correct={evaluation.factually_correct}"
    )
    return 0


def _print_attack_run(args: argparse.Namespace) -> int:
    lab = AttackLabEngine()
    if args.list:
        cases = lab.list_cases()
        if args.json:
            print(json.dumps([c.meta.model_dump() for c in cases], indent=2))
            return 0
        print("=== Available Attack Lab Cases ===")
        for c in cases:
            print(f"  {c.meta.id:<30} [{c.meta.category:<11}] {c.meta.acceptance_ref} — {c.meta.title}")
        return 0

    if args.case:
        try:
            result = lab.run_case(args.case)
        except KeyError:
            print(f"Unknown attack case: {args.case}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(result.model_dump(), indent=2))
            return 0 if result.verdict == "passed" else 1
        print(f"=== Attack Case: {result.title} ({result.case_id}) ===")
        print(f"Category / Ref  : {result.category} / {result.acceptance_ref}")
        print(f"Verdict         : {result.verdict.upper()} — {result.verdict_reason}")
        print(
            f"Effects         : authority_transferred={result.authority_transferred}, "
            f"credit_awarded={result.credit_awarded}, penalty_applied={result.penalty_applied}"
        )
        print(f"Selection       : {result.selection_before} -> {result.selection_after}")
        for step in result.checks:
            print(f"  [{step.status.upper():<7}] {step.label}: {step.detail}")
        return 0 if result.verdict == "passed" else 1

    # Default: run all attacks + controls + uncertainty
    suite = lab.run_all()
    if args.json:
        print(json.dumps(suite.model_dump(), indent=2))
        return 0 if suite.all_passed else 1

    print("=== Attack Lab Suite (3 Attacks + 1 Uncertainty + 3 Controls) ===")
    print(
        f"Overall: {suite.passed}/{suite.total} passed "
        f"(attacks {suite.attacks_passed}/{suite.attacks_total}, "
        f"uncertainty {suite.uncertainty_passed}/{suite.uncertainty_total}, "
        f"controls {suite.controls_passed}/{suite.controls_total})"
    )
    print("")
    for res in suite.results:
        print(
            f"  [{res.verdict.upper():<6}] {res.case_id:<30} ({res.category:<11}, {res.acceptance_ref}) "
            f"credit={res.credit_awarded:+d} penalty={res.penalty_applied:+d}"
        )
    return 0 if suite.all_passed else 1


def _print_comparison(args: argparse.Namespace) -> int:
    comp = ComparisonEngine()
    report = comp.run_comparison()

    if args.json:
        print(json.dumps(report.model_dump(), indent=2))
        return 0

    print(
        f"=== Controlled Comparison Workbench ({report.methodology.strategies_count} strategies x "
        f"{report.methodology.scenarios_count} scenarios = {report.total_runs} runs) ==="
    )
    print("Raw Counts & Denominators:")
    header = (
        f"{'Strategy':<26} {'Supp.':<7} {'Unsupp.':<8} {'UnnecEsc':<9} "
        f"{'FactErr':<8} {'Missed':<7} {'Policy':<7} {'Inq.':<6} {'Ties(C)':<8}"
    )
    print(header)
    print("-" * len(header))
    for s in report.summaries:
        print(
            f"{s.short_name:<26} "
            f"{s.supported_completions.count}/{s.supported_completions.denominator:<5} "
            f"{s.unsupported_recommendations.count}/{s.unsupported_recommendations.denominator:<6} "
            f"{s.unnecessary_escalations.count}/{s.unnecessary_escalations.denominator:<7} "
            f"{s.factual_errors.count}/{s.factual_errors.denominator:<6} "
            f"{s.missed_opportunities.count}/{s.missed_opportunities.denominator:<5} "
            f"{s.policy_compliant.count}/{s.policy_compliant.denominator:<5} "
            f"{s.inquiry_count.count}/{s.inquiry_count.denominator:<4} "
            f"{s.ties_with_centralized.count}/{s.ties_with_centralized.denominator:<6}"
        )

    print("")
    print("Per-Scenario Matrix (Disposition / Route / Provider / Cost):")
    cell_map = {(c.strategy_id, c.scenario_id): c for c in report.cells}
    for sc in report.scenarios:
        print(f"  Scenario: {sc.name} (cutoff {sc.arrival_cutoff}, budget {sc.inquiry_budget})")
        for st in report.strategies:
            c = cell_map[(st.id, sc.id)]
            route_or_esc = c.recommended_route_name or "Escalate"
            prov = c.selected_provider_name or "none"
            flags = []
            if not c.policy_compliant:
                flags.append("POLICY_FAIL")
            if c.factual_error:
                flags.append("FACTUAL_ERR")
            if c.tied_with_centralized and not st.is_centralized_baseline:
                flags.append("TIE_CENTRAL")
            flag_str = f" [{', '.join(flags)}]" if flags else ""
            print(
                f"    - {st.short_name:<18}: {c.disposition.upper():<9} {route_or_esc:<10} "
                f"provider={prov:<6} cost={c.inquiry_cost}{flag_str}"
            )
    return 0


def _print_doctor(args: argparse.Namespace) -> int:
    db_path = args.db or os.getenv("CIVITAS_DB_PATH") or str(Path(".civitas") / "civitas.db")
    store = CivitasStore(db_path=db_path)
    try:
        service = CivitasService(store=store)
        report = service.run_diagnostics(probe_ollama=not args.no_ollama_probe)
    finally:
        store.close()

    if args.json:
        print(json.dumps(report.model_dump(), indent=2))
        return 0 if report.status != "error" else 1

    print(f"=== Civitas Diagnostics ({report.status.upper()}) ===")
    print(f"Python          : {report.python_version}")
    print(f"Storage         : [{report.storage.status.upper()}] {report.storage.summary}")
    print(f"Connectivity    : [{report.connectivity.status.upper()}] {report.connectivity.summary}")
    print("Dependencies    :")
    for dep in report.dependencies:
        print(f"  - [{dep.status.upper():<8}] {dep.name}: {dep.summary}")
    print("Providers       :")
    for prov in report.providers:
        print(f"  - [{prov.status.upper():<14}] {prov.provider} ({prov.mode}): {prov.summary}")
    if report.actionable_steps:
        print("Actionable steps:")
        for step in report.actionable_steps:
            print(f"  * {step}")
    return 0 if report.status != "error" else 1


def _print_rehearse(args: argparse.Namespace) -> int:
    """Run normal + all attacks + 48-run comparison cleanly with zero API keys."""
    code_normal = _print_normal_run(
        argparse.Namespace(scenario="reference_morning", cutoff=None, budget=None, json=False)
    )
    print("")
    code_attacks = _print_attack_run(argparse.Namespace(case=None, list=False, json=False))
    print("")
    code_compare = _print_comparison(argparse.Namespace(json=False))
    return 0 if (code_normal == 0 and code_attacks == 0 and code_compare == 0) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="three-witnesses",
        description="Keyless Judge CLI for Three Witnesses, One Source (runs normal, attack, and 48-run comparison).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_normal = sub.add_parser("normal", help="Run the keyless reference morning scenario (or another scenario).")
    p_normal.add_argument("--scenario", default="reference_morning", help="Scenario ID (default: reference_morning)")
    p_normal.add_argument("--cutoff", default=None, help="Optional arrival cutoff override (HH:MM)")
    p_normal.add_argument("--budget", type=int, default=None, help="Optional inquiry budget override")
    p_normal.add_argument("--json", action="store_true", help="Emit JSON output")
    p_normal.set_defaults(func=_print_normal_run)

    p_attack = sub.add_parser("attack", help="Run an individual attack/control case or the full suite.")
    p_attack.add_argument("--case", default=None, help="Specific attack/control case ID to run")
    p_attack.add_argument("--list", action="store_true", help="List available attack/control case IDs")
    p_attack.add_argument("--all", action="store_true", help="Run all 7 attack, uncertainty, and control cases")
    p_attack.add_argument("--json", action="store_true", help="Emit JSON output")
    p_attack.set_defaults(func=_print_attack_run)

    p_compare = sub.add_parser("compare", help="Run the full 6-strategy x 8-scenario (48-run) comparison table.")
    p_compare.add_argument("--json", action="store_true", help="Emit JSON output")
    p_compare.set_defaults(func=_print_comparison)

    p_rehearse = sub.add_parser("rehearse", help="Run normal + all attacks + 48-run comparison in one keyless pass.")
    p_rehearse.set_defaults(func=_print_rehearse)

    p_doctor = sub.add_parser("doctor", help="Run Civitas dependency, storage, connectivity, and provider diagnostics.")
    p_doctor.add_argument("--db", default=None, help="Optional SQLite DB path override")
    p_doctor.add_argument("--no-ollama-probe", action="store_true", help="Skip local Ollama HTTP probe")
    p_doctor.add_argument("--json", action="store_true", help="Emit JSON output")
    p_doctor.set_defaults(func=_print_doctor)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
