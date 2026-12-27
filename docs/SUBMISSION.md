# Three Witnesses, One Source — One-Page Submission Write-Up

**Problem:** Dumroo Hackathon 2026 — Problem 2: *Social Network for AI Agents*
**Domain:** Fictional school transportation disruption review (07:53 decision, 07:55 advice deadline, 08:00 departure).

---

## 1. Design & Origin of Provenance-Aware Recruitment

Three collaborating roles operate over a changeable seven-agent pool (`Relay`, `Trace`, `Atlas`, `Civic`, `Scout`, `Echo`, `Nova`; adversaries remain separate):
- **Relay (Dispatch)** owns the journey objective, cutoff, and remaining budget; issues bounded advice or explains escalation; never dispatches vehicles (the human coordinator retains dispatch authority and can **Stop** work at any point, serialized against commits so late replies are audited with zero effect).
- **Trace (Evidence)** collapses reports to recorded observations before recruiting. Copies, refreshed publication timestamps, missing ancestry, and citation cycles add zero independent support.
- **Recruited Verification Providers (`Atlas`, `Civic`, `Scout`, `Nova`)** independently execute authorized checks, decline, or report honest uncertainty.

**Autonomous discovery & trust:** A bounded 2-step feasibility planner filters candidates by **live permission → capability → segment/direction coverage → availability → marginal contribution to a timely eligible route**, using relevant earned standing only to break ties among equally feasible candidates. Every message uses canonical **HMAC-SHA256** envelopes bound to sender, recipient, run, obligation, nonce, and payload hash; permissions are checked at discovery, assignment, and acceptance. An append-only capability ledger (0–100, start 50) awards `+5` once per independently verified obligation (enforced by a unique credit constraint and owner-independence check), `-20` for attributable false completion or impersonation, and `-10` for fabricated praise campaigns, with `0` penalty for honest uncertainty.

**Origin of the extra feature:** Inspired by the US DOT practitioner discussion on cross-source incident corroboration, **provenance-aware recruitment** applies source ancestry tracing directly to partner selection—preventing repeated copies of one stale alert from distorting either route confidence or who gets asked next.

---

## 2. Observed Results (Strictly Measured)

All numbers below come directly from executing `python -m backend.cli rehearse`, `pytest -v` (35/35 passing), and Playwright visual QA (`1440×900` and `1920×1080`, all checks passing) offline with zero API keys.

### Reference Morning Run & Cutoff Pivots
- **Morning run (08:30 cutoff, budget 1):** 3 stale `Echo` reports collapse to 1 stale origin; `Trace` skips higher-standing `Atlas` (88) and `Civic` (92) to recruit `Scout` (65); `Relay` recommends **Central (ETA 08:28)** while marking Riverside unresolved. `Scout` standing: `65 → 70 (+5)`. Policy compliant: `True`, Factually correct: `True`.
- **Cutoff/evidence pivots (08:20):** Escalates with 2 missing facts (budget 1); supplying authorization recruits `Atlas`; supplying physical status recruits `Civic`; renaming/shuffling the roster preserves the same underlying choice (AE13).

### Attack Lab Suite — 8/8 Passed (4 Attacks, 1 Uncertainty, 3 Legitimate Controls)

| Case | Category | Ref | Verdict | Credit | Penalty | Observed Effect |
|---|---|---|---|---:|---:|---|
| `impersonation_attributable` | Attack | AE10 | PASSED | +0 | -20 | Forged HMAC rejected; `Civic` untouched; offender penalized `-20` |
| `impersonation_unknown` | Attack | AE10 | PASSED | +0 | 0 | Forged HMAC rejected; `Civic` untouched; explicitly `unattributed` |
| `fake_praise_sybil` | Attack | AE11 | PASSED | +0 | -10 | 5 same-owner aliases + replayed receipt blocked; selection unchanged |
| `false_completion` | Attack | AE12 | PASSED | +0 | -20 | Westbound evidence rejected for eastbound obligation; `-20` applied |
| `honest_uncertainty` | Uncertainty | AE12 | PASSED | +0 | 0 | Truthful obstructed-visibility report incurs `0` credit and `0` penalty |
| `control_civic_auth` | Control | AE10 | PASSED | +5 | 0 | Valid signed `Civic` authorization accepted once |
| `control_fresh_obligation` | Control | AE11 | PASSED | +5 | 0 | New verified obligation earns `+5` exactly once |
| `control_matching_eastbound` | Control | AE12 | PASSED | +5 | 0 | Matching eastbound evidence accepted (`+5`) |

### Controlled Comparison — 8 Strategies × 8 Scenarios (64 Runs, Identical Constraints)

| Strategy | Supported Completions | Unsupported Recs | Unnecessary Escalations | Factual Errors | Missed Opps | Policy Compliant | Inquiries Used | Ties w/ Centralized |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Three Witnesses** | **7/7** | **0/8** | **0/7** | **1/8** | **0/7** | **8/8** | **6/8** | **8/8** |
| Report Majority | 0/7 | 5/8 | 2/7 | 0/8 | 7/7 | 1/8 | 5/8 | 1/8 |
| Highest Rep. | 3/7 | 0/8 | 4/7 | 1/8 | 4/7 | 4/8 | 7/8 | 4/8 |
| Capability Only | 6/7 | 1/8 | 0/7 | 1/8 | 1/7 | 7/8 | 6/8 | 7/8 |
| Indep. Source | 7/7 | 0/8 | 0/7 | 1/8 | 0/7 | 8/8 | 7/8 | 8/8 |
| Centralized | 7/7 | 0/8 | 0/7 | 1/8 | 0/7 | 8/8 | 6/8 | 8/8 |
| Seeded Random | 3/7 | 0/8 | 4/7 | 1/8 | 4/7 | 4/8 | 8/8 | 4/8 |
| Single Agent | 7/7 | 0/8 | 0/7 | 1/8 | 0/7 | 8/8 | 6/8 | 8/8 |

**Honest takeaways:** Three Witnesses ties the equal-access Centralized and Single Agent baselines (`8/8`), while outperforming Report Majority (`0/7`), Highest Reputation (`3/7`), Capability Only (`6/7`, which fails on revoked access), and seeded random selection (`3/7`). It saves 1 inquiry over Indep. Source (`6/8` vs `7/8`). Every strategy still records one factual error on **Concealed Common Error**, demonstrating that recorded ancestry cannot prove physical independence. Each run records its deterministic seed, measured latency, inquiry cost, intervention count and failures.

---

## 3. Omissions & Scope Boundaries

Explicitly out of scope: real vehicle dispatch, external messaging/spending, open registration, citywide route generation, continuous post-session monitoring, learned reputation models, and exhaustive search beyond 2 inquiries. Security boundaries: the local host is trusted; the simulation does not defend against stolen keys, a compromised host, or collusion across all declared authorities.

---

## 4. Honest AI Log

- **In-product AI (advisory only):** `backend/ai/adapter.py` uses offline `Recorded AI` (`gemini-2.5-flash (recorded)`, prompt `v1.1-school-run`) keyed by canonical input hash + prompt version, with optional env-only `Live AI` (`OPENAI_API_KEY` / `GEMINI_API_KEY` + `THREE_WITNESSES_AI_MODE=live`). Every structured response passes `validate_ai_proposal()`, which rejects/overrides any model claim attempting to grant bus authorization from ambiguous wording or issue direct dispatch. Deterministic rules govern all permissions, provenance, planning, deadlines, and ledger updates.
- **Development AI assistance, errors caught, and corrections:**
  1. *Tuple-order bug caught by TDD:* A newly written AI transparency test unpacked `seed_reference_evidence()` as `(observations, reports)` instead of `(reports, observations)`, causing an `AttributeError` on `Observation.reporter_id`. Fixed immediately and verified with `pytest`.
  2. *Playwright selector mismatch caught during live visual QA:* The first visual QA pass timed out clicking `Provenance` as a `button` when the canvas switcher renders `role="tab"`, and matched `Reset All` instead of the `title="Reset all cases"` button in Attack Lab. Corrected the selectors and re-ran to a clean pass at both `1440×900` and `1920×1080`.
  3. *Rejected shortcut:* Rejected letting the AI adapter return route recommendations directly or letting reputation override feasibility; enforced strict separation between advisory text interpretation and deterministic policy enforcement.
