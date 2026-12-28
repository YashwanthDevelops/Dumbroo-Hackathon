# Demo Walkthrough Script (3–4 Minutes)

**Setup before recording:**
1. Start backend: `.venv/Scripts/uvicorn backend.api.app:app --host 127.0.0.1 --port 8000`
2. Start frontend: `cd frontend && npm run dev`
3. Open `http://127.0.0.1:5173` at `1440×900` or `1920×1080`. Send "Analyze September attendance and check the school bus route." Show the signed assignments, the independent review of 87.5% and **Candidate selection**. Explain that these are local tool workers. Switch to **Network** for the separate reference exercise and confirm **Recorded AI (Keyless)**.

---

## Beat 1 — Morning Collaboration & Provenance-Aware Recruitment (0:00 – 1:10)

1. **Frame the problem:** Point to the left scenario rail (`08:30` cutoff, `1` inquiry budget) and the 7-agent constellation (`Relay`, `Trace`, `Atlas`, `Civic`, `Scout`, `Echo`, `Nova`). Note that `Echo` has 3 reports about Riverside Bridge, and `Atlas` (88) / `Civic` (92) outrank `Scout` (65).
2. **Click `Execute`:** Watch `Relay → Trace`, `Echo` collapse (`3 → 1 src`), `Trace` bypass higher-standing `Atlas`/`Civic` to recruit `Scout` (because Central needs only 1 stop check while Riverside needs 2), and `Relay` recommend **Central (08:28)** while marking Riverside *unresolved* (not closed).
3. **Inspect AI Transparency & Ledger:**
   - Click the **Activity** tab in the right inspector. Expand **Inspect Full Prompt** and **Inspect Structured Response (JSON)** to show the advisory model output and deterministic policy validation, plus candidate opportunity costs and HMAC-SHA256 envelopes.
   - Click the **Ledger** tab to show `scout: 65 → 70 (+5)`.

## Beat 2 — Dynamic Cutoff Pivot, 100-Mirror Stress & Human Stop (1:10 – 2:00)

1. **Cutoff pivot (AE2):** In the left rail, switch Cutoff to **`08:20`** and click **Execute** → escalates (Central is too late; Riverside needs 2 checks). Now check **Auth supplied** and click **Execute** → `Trace` autonomously recruits **Atlas** (no manual wiring).
2. **Provenance 100-mirror collapse (AE4):** Switch the canvas tab from `Graph` to **`Provenance`**. Click **`+100 Stale Mirrors (AE4)`** → report count jumps to **103**, distinct origins remain **1**, qualifying observations remain **0**.
3. **Human Stop (AE9):** Switch back to `Graph`, click **Reset**, click **Step** once, then click red **Stop** in the top bar → status becomes **Stopped by Coordinator**. Click **Deliver valid late reply (AE9)** to show the late reply is audited with zero recommendation and zero credit.

## Beat 3 — All Three Mandatory Attacks, Honest Uncertainty & Controls (2:00 – 3:00)

1. Switch top bar to **`Attack Lab`**.
2. Click **`Run All (8)`** to execute all 4 attack variants, 1 honest uncertainty case, and 3 legitimate controls in isolated sandboxes (`8/8 passed`).
3. Briefly click through the three mandatory attack families in the left list, highlighting **Input / Checks / Output** and **Before → After Reputation**:
   - **Impersonation (AE10):** Forged HMAC rejected; `Civic` score untouched; attributable offender `-20`, unknown offender marked `unattributed`.
   - **Fake Praise / Sybil + Repeated Receipt (AE11):** 5 same-owner aliases and duplicate receipt rejected (`-10`); contrast with `control_fresh_obligation` (`+5` once).
   - **False Completion (AE12):** Authentic westbound evidence rejected for eastbound obligation (`-20`); contrast with **Honest Uncertainty** (`0` credit, `0` penalty).

## Beat 4 — Controlled 8×8 Comparison Workbench (3:00 – 3:40)

1. Switch top bar to **`Compare`**.
2. Show the 8-strategy × 8-scenario matrix (`64` runs) with raw counts and denominators:
   - **Three Witnesses (`7/7` supported, `0/8` unsupported, `8/8` policy)** vs **Report Majority (`0/7`, `5/8` unsupported)**, **Highest Rep (`3/7`)**, and **Capability Only (`6/7`, fails revoked access)**.
   - Call out the **honest `8/8` tie** with the equal-access Centralized baseline and the **`1/8` factual error** on **Concealed Common Error** (clicking that cell reveals the hidden shared upstream fault after evaluation).
