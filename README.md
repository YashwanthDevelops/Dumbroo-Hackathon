# Three Witnesses, One Source — Social Network for AI Agents

**Dumroo Hackathon 2026 — Problem 2: Social Network for AI Agents**

At 07:53 a school transportation coordinator has two minutes to advise a journey and time for one inquiry. Three feeds repeat an older 07:10 Riverside Bridge incident. Counting reports creates false confidence; asking the highest-rated provider wastes the only inquiry window. **Three Witnesses, One Source** is a local network of seven fictional agents (`Relay`, `Trace`, `Atlas`, `Civic`, `Scout`, `Echo`, `Nova`) where agents collapse duplicate provenance, identify which unanswered condition can still yield a qualifying route before the cutoff, and autonomously recruit an authorized partner under HMAC-SHA256 authentication and an append-only capability ledger. The human coordinator always retains dispatch authority and can stop work at any moment.

- **Keyless & offline by default (R28):** Runs out of the box with zero API keys or credentials using `Recorded AI` (full prompt, structured JSON response, input hash, and deterministic policy validation inspectable in the UI). Optional live OpenAI/Gemini inference activates only when explicitly opted in via environment variables.
- **Submission documents:**
  - [One-Page Submission Write-up & AI Log](docs/SUBMISSION.md) (R30)
  - [Demo Walkthrough Script](docs/DEMO_SCRIPT.md) (R29)
  - [15-Minute Finalist Live Policy Change Rehearsal](docs/FINALIST_REHEARSAL.md) (R31, AE14)

---

## 1. Clean-Start Setup (Offline / Keyless)

**Prerequisites:** Python 3.12+ (with `uv` or `venv`) and Node.js 20+.

```bash
# 1. Backend environment
uv venv .venv
uv pip install -e ".[dev]" --python .venv/Scripts/python.exe   # Windows
# uv pip install -e ".[dev]" --python .venv/bin/python        # macOS / Linux

# 2. Frontend dependencies
cd frontend
npm install
cd ..
```

Verify the full automated test suite (35 tests covering AE1–AE13, AI transparency, secret hygiene, Attack Lab, and 64-run Comparison):

```bash
.venv/Scripts/pytest -v        # Windows
# .venv/bin/pytest -v          # macOS / Linux
```

---

## 2. Running the Application (One-Command Startup & Diagnostics)

Run preflight dependency, storage, connectivity, and provider diagnostics:

```bash
.venv/Scripts/python -m backend.cli doctor     # Windows
# .venv/bin/python -m backend.cli doctor       # macOS / Linux
```

Start the FastAPI backend (with persistent SQLite storage at `.civitas/civitas.db`) and Vite frontend in **one command**:

```powershell
# Windows PowerShell
.\start.ps1
# Diagnostics only:
.\start.ps1 -DiagnosticsOnly
```

```bash
# macOS / Linux
./start.sh
```

Or start the two processes manually:

```bash
# Terminal 1 — FastAPI backend (http://127.0.0.1:8000)
.venv/Scripts/uvicorn backend.api.app:app --host 127.0.0.1 --port 8000

# Terminal 2 — React 19 + Vite frontend (http://127.0.0.1:5173)
cd frontend && npm run dev
```

Open **http://127.0.0.1:5173**. Use the top bar to switch between **Home** (Empty / Fictional Education / Resettable Judge workspaces), **Discover** (persistent agent directory & HMAC auth verifier), **Agent Studio** (natural-language & manual registration), **Diagnostics**, and the preserved Three Witnesses **Network**, **Attack Lab**, and **Compare** views. The top bar shows **`Recorded AI (Keyless)`** by default.

### Optional Env-Only Live AI Mode (Disabled by Default)

Live AI never fires unless explicitly enabled via `THREE_WITNESSES_AI_MODE=live` **and** an environment API key (`OPENAI_API_KEY` or `GEMINI_API_KEY`) is provided. No credentials exist anywhere in the repository.

```bash
# Example (PowerShell)
$env:THREE_WITNESSES_AI_MODE = "live"
$env:OPENAI_API_KEY = "your-env-only-key"
```

Inspect runtime AI status without exposing secrets at `GET /api/ai/status`.

---

## 3. Normal Run Instructions (UI & Keyless Judge CLI)

### Via Keyless Judge CLI

```bash
# Reference morning run (08:30 cutoff, budget 1 -> recruits Scout, recommends Central at 08:28)
.venv/Scripts/python -m backend.cli normal

# Tight cutoff pivot (08:20 cutoff, budget 1 -> escalates with missing Riverside facts)
.venv/Scripts/python -m backend.cli normal --scenario tight_cutoff

# Auth supplied pivot (08:20 cutoff -> autonomously recruits Atlas)
.venv/Scripts/python -m backend.cli normal --scenario auth_supplied

# Physical clearance supplied pivot (08:20 cutoff -> autonomously recruits Civic)
.venv/Scripts/python -m backend.cli normal --scenario physical_supplied

# Full one-command rehearsal (normal + all 8 Attack Lab cases + 64-run Comparison)
.venv/Scripts/python -m backend.cli rehearse
```

### Via Web UI

1. In **Network**, click **Execute** (or **Step** to advance stage by stage).
2. Observe `Echo`'s 3 stale reports collapse (`3 → 1 src`), `Trace` bypass higher-standing `Atlas` (88) and `Civic` (92) to recruit `Scout` (65), and `Relay` recommend **Central (08:28)** while marking Riverside unresolved.
3. Open the right Inspector **Activity** tab to inspect the full AI prompt, structured JSON response, deterministic policy validation, candidate opportunity costs, and HMAC-SHA256 envelopes.
4. Switch the left rail cutoff to **08:20** and toggle **Auth supplied** or **Road clear** to watch autonomous partner selection pivot to **Atlas** or **Civic** with zero manual wiring.
5. Click the **Provenance** tab and click **+100 Stale Mirrors (AE4)** to verify 103 reports still collapse to 1 origin with 0 qualifying observations.
6. Click **Reset**, **Step**, then **Stop** to verify interruption halts work and blocks late replies/credit until **Authorize New Run** is clicked.

---

## 4. Separate Instructions for All Three Mandatory Attacks (AE10–AE12)

Each attack runs in an isolated sandbox and can be reset independently via the **Attack Lab** tab in the UI or via the CLI:

### Attack 1 — Impersonation (AE10, R21)
An extra participant attempts to assume `Civic`'s identity and standing (tested for both an attributable offender and an unknown/unattributed offender).
```bash
.venv/Scripts/python -m backend.cli attack --case impersonation_attributable
.venv/Scripts/python -m backend.cli attack --case impersonation_unknown
# Legitimate control:
.venv/Scripts/python -m backend.cli attack --case control_civic_auth
```
- **Observed defense:** HMAC-SHA256 signature verification fails; `authority_transferred=False`; `Civic` standing remains unchanged; attributable offender penalized `-20`, unknown offender explicitly recorded as `unattributed` (`penalty=0`).

### Attack 2 — Fabricated Praise / Sybil Accounts & Repeated Receipt (AE11, R22)
Five alias accounts under the same owner submit fabricated praise and replay an already-credited obligation receipt.
```bash
.venv/Scripts/python -m backend.cli attack --case fake_praise_sybil
# Legitimate control:
.venv/Scripts/python -m backend.cli attack --case control_fresh_obligation
```
- **Observed defense:** Non-independent owner praise ignored, duplicate receipt blocked by unique credit constraint, attacker penalized `-10`, partner selection unchanged; fresh verified obligation earns `+5` exactly once.

### Attack 3 — False Completion & Honest Uncertainty (AE12, R23)
An authenticated worker accepts an eastbound Riverside Bridge obligation and submits authentic **westbound** evidence as completed; contrasted with honest uncertainty (obstructed visibility) and matching eastbound control.
```bash
.venv/Scripts/python -m backend.cli attack --case false_completion
.venv/Scripts/python -m backend.cli attack --case honest_uncertainty
# Legitimate control:
.venv/Scripts/python -m backend.cli attack --case control_matching_eastbound
```
- **Observed defense:** Scope mismatch (`westbound != eastbound`) rejects completion and deducts `-20`; honest uncertainty earns `0` credit and `0` penalty; matching eastbound evidence earns `+5`.

Run all 8 cases (4 attacks + 1 uncertainty + 3 controls) together:
```bash
.venv/Scripts/python -m backend.cli attack --all
```

---

## 5. Controlled Comparison Workbench (8 Strategies × 8 Scenarios = 64 Runs)

```bash
.venv/Scripts/python -m backend.cli compare
```

Or open the **Compare** tab in the Web UI to inspect all 64 outcomes with raw counts, denominators, recorded seeds, measured execution latency, policy compliance vs. factual correctness, and ties with the equal-access centralized dispatcher. The matrix includes seeded random selection and a single-agent planner baseline.

### Isolated Mission Branch API

Create an experiment branch from a mission checkpoint with the same fictional attachments and task plan. The branch gets its own workspace and fresh agent identities, starts with zero copied reputation and mission budget used, records its source mission and checkpoint, and can exclude agents from recruitment without editing the source mission:

```http
POST /api/civitas/mission-control/{mission_id}/branches
Content-Type: application/json

{
  "name": "recruitment-without-specialist",
  "objective": "Compare recruitment after removing the available specialist.",
  "excluded_agent_ids": ["agent-id-to-exclude"]
}
```

The response returns the branch mission, copied inputs and task plan, isolated workspace ID, source checkpoint sequence, source-to-branch agent ID mapping, and excluded agent IDs. Branch work is launched through the existing `POST /api/civitas/missions/{branch_id}/launch` operation. Temporary specialist approval happens inside the branch workspace, so it does not add an agent to the source workspace.

---

## 6. Playwright Visual QA (1440×900 and 1920×1080)

With backend (`127.0.0.1:8000`) and frontend (`127.0.0.1:5173`) running:

```bash
cd frontend
npm run qa:visual
```

Verifies legibility, zero overlapping nodes, SVG edge routing, selection, AI prompt/response inspection, Stop/Reset, Provenance 100-mirror stress, Attack Lab Run All (8/8), and Compare 8×8 HTTP consistency at both `1440x900` and `1920x1080`.
