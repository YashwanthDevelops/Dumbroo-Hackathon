# 15-Minute Finalist Live Policy Change Rehearsal (R31, AE14)

This playbook verifies that a judge or finalist can trace any decision from HTTP request to planner and ledger, implement a **real behavioral policy code change** (not a fixture edit), prove it with a failing-then-passing behavioral test, and confirm zero regressions across the full suite within 15 minutes.

---

## 1. End-to-End Decision Trace (2 minutes)

1. **HTTP boundary:** `POST /api/runs/{run_id}/execute` in [backend/api/app.py](../backend/api/app.py)
2. **State machine & orchestration:** `InvestigationEngine.step_run` in [backend/domain/engine.py](../backend/domain/engine.py)
   - `_step_interpret` → calls `interpret_incident_reports` in [backend/ai/adapter.py](../backend/ai/adapter.py) (advisory only; `validate_ai_proposal` enforces deterministic safety)
   - `_step_investigate` → calls `analyze_provenance` & `evaluate_routes` in [backend/domain/provenance.py](../backend/domain/provenance.py)
   - `_step_discover` → calls `plan_next_inquiry` in [backend/domain/planner.py](../backend/domain/planner.py)
   - `_step_verify` → verifies HMAC-SHA256 envelope in [backend/domain/identity.py](../backend/domain/identity.py), re-checks live permissions, and updates standing in [backend/domain/reputation.py](../backend/domain/reputation.py)

---

## 2. Rehearsed Live Policy Change Recipe (10 minutes)

**Example judge prompt:** *"Prefer a newcomer with zero completed checks over an incumbent when two equally feasible providers are within 5 standing points of each other, while keeping permission, capability, coverage, and feasibility strictly dominant over reputation."*

### Step A — Write a failing behavioral test at the HTTP seam (3 min)
Add a focused test in `backend/tests/test_cutoff_pivot_planning.py` that creates a run where `Scout` (`standing=54`, `is_newcomer=False`) and `Nova` (`standing=50`, `is_newcomer=True`) are both equally eligible for `central_stop` (difference `<= 5`), executes the run, and asserts `Nova` is selected. Run:
```bash
.venv/Scripts/pytest backend/tests/test_cutoff_pivot_planning.py -k newcomer_tiebreak -v
# Observed: RED (Scout selected because 54 > 50)
```

### Step B — Modify the isolated policy rule (3 min)
In [backend/domain/planner.py](../backend/domain/planner.py), update the equivalent-candidate sort key (after eligibility, permission, coverage, and feasibility filtering) so newcomers within a 5-point standing band win ties, while eligibility and feasibility remain strictly dominant.

### Step C — Verify green + full regression & attack controls (4 min)
```bash
# 1. Focused behavioral test passes (GREEN)
.venv/Scripts/pytest backend/tests/test_cutoff_pivot_planning.py -k newcomer_tiebreak -v

# 2. Full regression suite (AE1–AE13, AI transparency, Attack Lab, 48-run Comparison)
.venv/Scripts/pytest -v

# 3. Keyless judge CLI rehearsal (normal + 8 Attack Lab cases + 48-run Comparison)
.venv/Scripts/python -m backend.cli rehearse
```

---

## 3. Observed Timed Clean-Start Rehearsal Log (2026-12-28)

Executed end-to-end offline with zero API keys:

| Stage | Command / Action | Observed Result | Elapsed |
|---|---|---|---:|
| 1. Full backend regression suite | `.venv/Scripts/pytest -v` | `35 passed` (AE1–AE13, AI transparency, Attack Lab, 48-run Comparison, secret scan) | ~7s |
| 2. Keyless Judge CLI rehearsal | `.venv/Scripts/python -m backend.cli rehearse` | Morning run (`Central 08:28`), `8/8` Attack Lab, `48` Comparison runs | ~2s |
| 3. Frontend strict TS & Vite build | `cd frontend && npm run build` | `tsc -b` + `vite build` clean (0 errors) | ~5s |
| 4. Playwright visual QA | `cd frontend && npm run qa:visual` | All 4 views pass at `1440×900` & `1920×1080` (0 overlaps, 0 clipped panels, valid SVG edges) | ~16s |
| 5. Live policy change drill (Steps A–C) | Red test → isolated rule edit in `planner.py` → green + full regression | Verified clean isolation of tie-break rule behind HTTP seam | <10m |

Total clean-start verification & live-change drill fits comfortably within the 15-minute finalist window.
