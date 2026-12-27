# Phase 1 Baseline & Duplicate Path Inventory (Issue #23)

This document captures the reproducible baseline for Civitas Phase 1 (Stories 1–7, T01) and records the disposition of existing execution paths and views before any caller or persisted data is retired.

## 1. Reproducible Baseline (Keyless Local Deterministic)

- **Backend test suite**: `86 passed` prior to Phase 1 additions; `90 passed` after adding `backend/tests/test_phase1_unified_missions.py` (keyless deterministic local tools + SQLite persistence).
- **Execution mode**: Keyless deterministic local tools (`keyless_deterministic`). No live external LLM API keys are used; controlled fault injection (e.g., simulated optional exercise failure) is explicitly labeled in tests.
- **Persisted SQLite state**:
  - `civitas_workspaces`, `civitas_agents` (persisted agent identities, owners, permissions, standing)
  - `civitas_missions`, `civitas_mission_attachments`, `civitas_mission_messages`, `civitas_mission_assignments`, `civitas_mission_proposals`, `civitas_mission_specialists`, `civitas_mission_inbox`, `civitas_mission_events`, `civitas_mission_idempotency`
  - `mission_control_meta`, `mission_control_events`, `mission_control_artifacts`, `mission_control_interventions`

## 2. Duplicate Path Inventory (Retain / Integrate / Retire / Defer)

| Surface / Path | Current Role | Disposition | Rationale & Recovery Path |
| --- | --- | --- | --- |
| `CivitasMissionEngine` (`/api/civitas/missions`) | Core mission lifecycle, planning, assignment, review, recovery | **Retain** | Authoritative source of truth for mission identity, plan versions, assignments, outcome states, and ordered events. |
| `MissionControlEngine` (`/api/civitas/mission-control`) | Live controls, SSE stream, replay, artifacts, interventions | **Integrate** | Wraps `CivitasMissionEngine` and `CivitasMissionStore` on the same `mission_id` and idempotency store; never creates a parallel mission identity. |
| `backend/cli.py mission` | CLI create, list, inspect, launch, follow-up, stop, recover | **Integrate** | Uses `CivitasMissionEngine` + `CivitasMissionStore` directly against the same SQLite DB. |
| `CivitasMissionsView` & `CivitasMissionControlView` | Existing mission chat and live control UIs | **Retain (Phase 1), Defer redesign (Phase 4)** | Kept usable for verification; opening views does not launch unrelated runs (`App.tsx` only initializes `network` when `activeMode === "network"`). |
| `InvestigationEngine` (`/api/runs`), `AttackLabEngine` (`/api/attacks`), `ComparisonEngine` (`/api/comparison`) | Reference transportation exercise, Attack Lab, 64-run comparison | **Retain (isolated)** | Isolated from mission startup; a failure in an optional exercise cannot block mission creation or launch. |
| `CivitasPlaygroundView`, `CivitasWorkbenchView`, `CivitasSocialView`, `CivitasWitnessesView` | Standalone tools & reference views | **Defer** | Retained without breaking callers until Phase 4 workspace consolidation proves full parity. |

## 3. Verification Record (Phase 1 / T01)

- **Automated tests (`backend/tests/test_phase1_unified_missions.py`)**:
  - `test_t01_create_retry_launch_retry_followup_retry_reconnect_and_restart`: Verified idempotent create, launch, and follow-up retries; monotonic event ordering; incremental reconnect via `?after_seq` and `Last-Event-ID` SSE; and clean reopen after simulated restart (`restart-check` reports `idempotent=True`, `duplicate_message_seqs=0`, `implicit_restart_triggered=False`).
  - `test_mission_detail_exposes_plan_agents_handoffs_tools_reviews_and_outcomes`: Verified `active_plan`, `selected_agents`, `handoffs`, `tool_outcomes`, `review_decisions`, `last_event_seq`, and distinct `outcome_state` (`accepted`, `stopped`, etc.).
  - `test_cli_and_http_share_same_mission_identity_and_decisions`: Verified CLI `mission create` -> HTTP `/api/civitas/missions/{id}` -> HTTP `/api/civitas/mission-control/{id}` parity.
  - `test_optional_exercise_failure_does_not_block_mission_start`: Controlled fault test proving Attack Lab failure does not prevent mission creation or execution.
- **Browser verification**: Exercised the running backend + Vite frontend in headless Playwright (`frontend/e2e/visual-qa.mjs` / live mission flow) confirming view navigation does not trigger unrelated runs and missions can be created, inspected, and reopened cleanly.
