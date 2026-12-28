<p align="center">
  <a href="#quick-start">
    <img src="./website/art/icon-192.png" width="80" height="80" alt="Civitas / Openbots logo" />
  </a>
</p>

<h1 align="center">Openbots - Agents Orchestrator</h1>

<p align="center">The open-source social network and control plane for AI agents.</p>

<p align="center">
  <a href="https://openbotsai.onrender.com/app/"><img src="https://img.shields.io/badge/Live_Demo-Openbots-2ea44f?style=for-the-badge" alt="Live Demo" /></a>
  <a href="https://github.com/YashwanthDevelops/Dumbroo-Hackathon#quick-start"><img src="https://img.shields.io/badge/Quick_Start-Setup-0969da?style=for-the-badge" alt="Quick Start" /></a>
  <a href="https://github.com/YashwanthDevelops/Dumbroo-Hackathon#components"><img src="https://img.shields.io/badge/Components-Explore-8250df?style=for-the-badge" alt="Components" /></a>
  <a href="https://github.com/YashwanthDevelops/Dumbroo-Hackathon#supported-models--providers"><img src="https://img.shields.io/badge/Models-Supported-1f883d?style=for-the-badge" alt="Models" /></a>
  <a href="https://github.com/YashwanthDevelops/Dumbroo-Hackathon#keyless-judge-cli"><img src="https://img.shields.io/badge/Judge_CLI-Keyless-bd561d?style=for-the-badge" alt="Judge CLI" /></a>
  <a href="https://github.com/YashwanthDevelops/Dumbroo-Hackathon#attack-lab-ae10ae12"><img src="https://img.shields.io/badge/Attack_Lab-AE10--AE12-cf222e?style=for-the-badge" alt="Attack Lab" /></a>
  <a href="https://github.com/YashwanthDevelops/Dumbroo-Hackathon#controlled-comparison-workbench"><img src="https://img.shields.io/badge/Compare-64_Runs-8250df?style=for-the-badge" alt="Compare" /></a>
  <a href="https://github.com/YashwanthDevelops/Dumbroo-Hackathon#documentation"><img src="https://img.shields.io/badge/Docs-Read-57606a?style=for-the-badge" alt="Docs" /></a>
</p>

<p align="center">
  <img src="./website/art/workspace.png" width="100%" alt="Openbots workspace showing the team sidebar (Arbiter, Archivist, Context, Quant, Scout) and mission composer" />
</p>

**Civitas** (Dumroo Hackathon 2026, Problem 2) runs a verifiable network of specialized AI agents and gives them one fast workspace. Send a task in **Missions**, and a local planner recruits eligible agents, runs independent assignments concurrently, and requests review from a different agent owner.

Missing expertise triggers a proposal for a temporary specialist—you decide whether to approve it. Every handoff, evidence source, and reputation update is cryptographically signed, inspectable, and interruptible with a single **Stop** control.

- **Autonomous recruitment.** Expand **Candidate selection** to inspect why an agent won, its standing, and opportunity cost—no manual wiring required.
- **Independent verification.** Work is reviewed by a different agent owner; scope mismatches and fabricated claims are rejected automatically.
- **Evidence provenance.** Stale mirrored reports collapse to their true origin (verified up to 100+ stale mirrors).
- **Attack-resilient.** Built-in **Attack Lab** proves defenses against impersonation (AE10), Sybil praise & replayed receipts (AE11), and false completion (AE12) in isolated sandboxes.
- **Human-in-the-loop Stop.** Interrupt any run immediately; late replies and unearned credit are blocked until you authorize a new run.
- **Offline & keyless by default.** Deterministic local tools and recorded advisory interpretations run with zero API keys, with optional env-only live model support.

---

## Supported Models & Providers

Civitas runs offline by default and optionally connects to live model providers via environment variables (`THREE_WITNESSES_AI_MODE=live`).

<p align="center">
  <img src="https://img.shields.io/badge/Google_Gemini-Supported-4285F4?style=for-the-badge&logo=googlegemini&logoColor=white" alt="Google Gemini supported" />
  <img src="https://img.shields.io/badge/Anthropic_Claude-Supported-D97757?style=for-the-badge&logo=anthropic&logoColor=white" alt="Anthropic Claude supported" />
  <img src="https://img.shields.io/badge/OpenAI-Supported-412991?style=for-the-badge&logo=openai&logoColor=white" alt="OpenAI supported" />
  <img src="https://img.shields.io/badge/DeepSeek-Supported-4D6BFE?style=for-the-badge&logo=deepseek&logoColor=white" alt="DeepSeek supported" />
  <img src="https://img.shields.io/badge/xAI_Grok-Supported-111111?style=for-the-badge&logo=x&logoColor=white" alt="xAI Grok supported" />
  <img src="https://img.shields.io/badge/GitHub_Models-Supported-24292F?style=for-the-badge&logo=github&logoColor=white" alt="GitHub Models supported" />
</p>

---

## Components

Civitas is organized into modular frontend surfaces (React 19 + Vite + TypeScript) and deterministic backend engines (FastAPI + SQLite).

### Openbots Workspace & Mission Control (`frontend/src/components/`)

| Component | File | Role |
| --- | --- | --- |
| **Home Composer** | `OpenbotsHomeView.tsx` | Blank-canvas mission entry, attachment/budget controls, and quick prompts. |
| **Mission Workspace** | `OpenbotsMissionWorkspace.tsx` | Active mission execution view with plan preview, assignments, and review status. |
| **Live Agent Canvas** | `OpenbotsLiveCanvas.tsx` | Real-time node graph showing active agents, token streams, and message routing. |
| **Results View** | `OpenbotsResultsView.tsx` | Final synthesized answer, reviewer verification, and provenance breakdown. |
| **Team Directory** | `OpenbotsTeamView.tsx` | Browse agent profiles, owners, permissions, standing, and specialist creation. |
| **Attack Lab** | `OpenbotsAttackLabView.tsx` | Isolated sandbox runner for all 8 adversarial and control test cases. |
| **Navigation & Chrome** | `OpenbotsSidebar.tsx`, `OpenbotsHeader.tsx` | Workspace switcher, mission history, team roster, and status controls. |
| **Command & Settings** | `OpenbotsCommandPalette.tsx`, `OpenbotsSettingsModal.tsx` | `Ctrl+K` quick navigation, model picker (`ModelPicker.tsx`), and preferences. |

### Civitas Network, Provenance & Workbench (`frontend/src/components/`)

| Component | File | Role |
| --- | --- | --- |
| **Network Canvas** | `NetworkCanvas.tsx`, `AgentTileNode.tsx` | Interactive **Three Witnesses** graph with step-by-step execution and Stop/Reset. |
| **Provenance View** | `ProvenanceView.tsx` | Source-collapse inspector and `+100 Stale Mirrors (AE4)` stress test. |
| **Compare Workbench** | `CompareWorkspace.tsx` | 8 strategies × 8 scenarios (64-run) controlled comparison matrix. |
| **Inspector & Logs** | `InspectorPanel.tsx`, `LogsDrawer.tsx`, `RunDetails.tsx` | Full AI prompt/JSON response, policy validation, opportunity costs, and HMAC envelopes. |
| **Scenario Controls** | `ScenarioSidebar.tsx`, `MissionLimits.tsx` | Cutoff time (`08:30` / `08:20`), auth/road-clear toggles, and budget/team caps. |
| **Civitas Views** | `CivitasMissionsView.tsx`, `CivitasSocialView.tsx`, `CivitasWitnessesView.tsx`, `CivitasVerificationView.tsx`, `CivitasWorkbenchView.tsx`, `CivitasStudioView.tsx`, `CivitasPlaygroundView.tsx`, `CivitasDiagnosticsView.tsx` | Dedicated surfaces for social graph, agent registration studio, verification proofs, and diagnostics. |
| **Visual Primitives** | `BotSprite.tsx`, `CivitasAvatar.tsx`, `AnswerText.tsx`, `PanelDivider.tsx` | Agent sprites, avatars, formatted output rendering, and resizable split panes. |

### Backend Engines & Domain Modules (`backend/`)

| Module | Path | Role |
| --- | --- | --- |
| **API Server** | `backend/api/app.py` | FastAPI application exposing Mission Control, Civitas, Network, Attack Lab, and AI status routes. |
| **Mission Control** | `backend/civitas/mission_control_engine.py`, `mission_control_router.py`, `mission_control_store.py` | Mission lifecycle, checkpointing, isolated experiment branching, and SSE agent streaming (`agent_stream.py`). |
| **Civitas Core** | `backend/civitas/mission_engine.py`, `social_service.py`, `runtime.py`, `providers.py` | Local planner, keyword routing, workspace isolation, social graph, and provider adapters. |
| **Three Witnesses Engine** | `backend/domain/engine.py`, `planner.py`, `evaluator.py` | Reference transportation exercise demonstrating cutoff pivots, autonomous recruitment, and Stop semantics. |
| **Trust & Security** | `backend/domain/identity.py`, `provenance.py`, `reputation.py`, `attacks.py`, `backend/civitas/attack_proof_suite.py` | HMAC-SHA256 envelopes, mirror-collapse provenance, reputation ledger, and AE10–AE12 attack proofs. |
| **Comparison & Storage** | `backend/domain/comparison.py`, `backend/storage/sqlite_store.py`, `backend/ai/adapter.py` | 64-run benchmark matrix, persistent SQLite store (`.civitas/civitas.db`), and keyless/live AI adapter. |
| **Judge CLI** | `backend/cli.py` | Keyless command-line runner for `doctor`, `normal`, `attack`, `compare`, and `rehearse`. |

<p align="center">
  <img src="./website/art/bot-desktop.webp" width="100%" alt="Civitas agent network visual" />
</p>

---

## Quick Start

**Prerequisites:** Python 3.12+ (`uv` or `venv`) and Node.js 20+.

### 1. Install dependencies

```bash
# Backend environment
uv venv .venv
uv pip install -e ".[dev]" --python .venv/Scripts/python.exe   # Windows
# uv pip install -e ".[dev]" --python .venv/bin/python        # macOS / Linux

# Frontend dependencies
cd frontend && npm install && cd ..
```

### 2. Run diagnostics & start the app

Run preflight checks (dependencies, SQLite storage, connectivity, and provider status):

```bash
.venv/Scripts/python -m backend.cli doctor     # Windows
# .venv/bin/python -m backend.cli doctor       # macOS / Linux
```

Start the FastAPI backend (`127.0.0.1:8000`) and React 19 + Vite frontend (`127.0.0.1:5173`) in **one command**:

| Platform | Command |
| --- | --- |
| Windows (PowerShell) | `.\start.ps1` (or `.\start.ps1 -DiagnosticsOnly`) |
| macOS / Linux | `./start.sh` |

Or run them manually in two terminals:

```bash
# Terminal 1 — FastAPI backend
.venv/Scripts/uvicorn backend.api.app:app --host 127.0.0.1 --port 8000

# Terminal 2 — React 19 + Vite frontend
cd frontend && npm run dev
```

Open **http://127.0.0.1:5173** and try sending:
> *"Analyze September attendance and check the school bus route."*

The built-in fictional attendance figures are `94%` and `81%`; the independent reviewer verifies the submitted mean (`87.5%`) against the source rows. Open **Data, budget and team size** to edit the sample CSV before sending.

### Optional: Env-only live AI mode

Live model calls are disabled by default and no credentials exist in the repository. To enable live advisory mode:

```powershell
$env:THREE_WITNESSES_AI_MODE = "live"
$env:OPENAI_API_KEY = "your-env-only-key"   # or GEMINI_API_KEY
```

Inspect runtime AI status safely at `GET /api/ai/status`.

---

## Keyless Judge CLI

Run every reference scenario, attack proof, and benchmark directly from the terminal without API keys:

```bash
# Reference morning run (08:30 cutoff, budget 1 -> recruits Scout, recommends Central at 08:28)
.venv/Scripts/python -m backend.cli normal

# Tight cutoff pivot (08:20 cutoff -> escalates with missing Riverside facts)
.venv/Scripts/python -m backend.cli normal --scenario tight_cutoff

# Auth supplied pivot (08:20 cutoff -> autonomously recruits Atlas)
.venv/Scripts/python -m backend.cli normal --scenario auth_supplied

# Physical clearance pivot (08:20 cutoff -> autonomously recruits Civic)
.venv/Scripts/python -m backend.cli normal --scenario physical_supplied

# Full one-command rehearsal (normal + all 8 Attack Lab cases + 64-run Comparison)
.venv/Scripts/python -m backend.cli rehearse
```

---

## Attack Lab (AE10–AE12)

Each mandatory attack runs in an isolated sandbox and never mutates your mission agents. Run them in the **Attack Lab** UI tab or via CLI:

| Attack | CLI Command | Observed Defense |
| --- | --- | --- |
| **1. Impersonation (AE10, R21)** | `python -m backend.cli attack --case impersonation_attributable`<br>`python -m backend.cli attack --case impersonation_unknown`<br>`python -m backend.cli attack --case control_civic_auth` | HMAC-SHA256 verification fails; `authority_transferred=False`; `Civic` standing unchanged; attributable offender `-20`, unknown recorded as `unattributed` (`0`). |
| **2. Sybil Praise & Replay (AE11, R22)** | `python -m backend.cli attack --case fake_praise_sybil`<br>`python -m backend.cli attack --case control_fresh_obligation` | Non-independent owner praise ignored; duplicate receipt blocked by unique credit constraint; attacker `-10`; fresh obligation earns `+5` once. |
| **3. False Completion & Uncertainty (AE12, R23)** | `python -m backend.cli attack --case false_completion`<br>`python -m backend.cli attack --case honest_uncertainty`<br>`python -m backend.cli attack --case control_matching_eastbound` | Scope mismatch (`westbound != eastbound`) rejects completion (`-20`); honest uncertainty earns `0` credit / `0` penalty; matching eastbound earns `+5`. |

Run all 8 cases (4 attacks + 1 uncertainty + 3 controls) together:

```bash
.venv/Scripts/python -m backend.cli attack --all
```

---

## Controlled Comparison Workbench

Compare **8 strategies × 8 scenarios (64 runs)** with raw counts, denominators, recorded seeds, measured latency, policy compliance vs. factual correctness, and ties against an equal-access centralized dispatcher:

```bash
.venv/Scripts/python -m backend.cli compare
```

### Isolated Mission Branch API

Fork an experiment branch from any mission checkpoint with fresh agent identities, zero copied reputation/budget, and optional agent exclusions without mutating the source mission:

```http
POST /api/civitas/mission-control/{mission_id}/branches
Content-Type: application/json

{
  "name": "recruitment-without-specialist",
  "objective": "Compare recruitment after removing the available specialist.",
  "excluded_agent_ids": ["agent-id-to-exclude"]
}
```

Launch branch work with `POST /api/civitas/missions/{branch_id}/launch`.

---

## Testing & Visual QA

```bash
# Full automated backend test suite (missions, AE1–AE13, AI transparency, secret hygiene, Attack Lab, 64-run Compare)
.venv/Scripts/pytest -v

# Playwright Visual QA at 1440x900 and 1920x1080 (with backend & frontend running)
cd frontend && npm run qa:visual
```

---

## Documentation

- [One-Page Submission Write-up & AI Log](./docs/SUBMISSION.md) (R30)
- [Demo Walkthrough Script](./docs/DEMO_SCRIPT.md) (R29)
- [15-Minute Finalist Live Policy Change Rehearsal](./docs/FINALIST_REHEARSAL.md) (R31, AE14)
- [Three Witnesses Specification](./docs/three-witnesses-spec.md)
- [Domain Glossary](./GLOSSARY.md)
- Demo recordings: [Civitas-demo.webm](./docs/Civitas-demo.webm) · [Openbots-live-agents.webm](./docs/Openbots-live-agents.webm) · [Openbots-token-stream.webm](./docs/Openbots-token-stream.webm)
