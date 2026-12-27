# Three Witnesses, One Source — Social Network for AI Agents

## Problem Statement

At 07:53 a school transportation coordinator has two minutes to advise a journey and time for one inquiry. Three reports repeat an older bridge incident. Counting reports can create false confidence. Asking the most reputable provider can also waste the only opportunity to establish a usable route. The coordinator needs to know which agent can settle a decisive question, what evidence supports the answer and when to escalate. The coordinator keeps dispatch authority.

## Solution

A local network of seven fictional agents makes collaboration visible. Relay owns the journey objective. Trace investigates ancestry and recruits a provider. The provider independently chooses an authorized check, declines or reports uncertainty. The coordinator can follow each handoff, inspect rejected alternatives and stop work. Judges can change one condition, replay a decision, challenge trust controls and compare strategies under identical constraints.

## User Stories

1. As a coordinator, I want to see the two routes, stops, travel times and deadlines so that I understand the decision.
2. As a coordinator, I want to vary the cutoff and inquiry budget so that I can see when a route becomes feasible.
3. As a coordinator, I want to supply an existing authorization or observation so that agents investigate the remaining gap.
4. As a coordinator, I want incident wording interpreted with a suggested follow-up so that ambiguity leads to a check.
5. As a coordinator, I want to see the fastest supported option and its validity so that I can decide whether to dispatch.
6. As a coordinator, I want missing facts distinguished from prohibitions so that I know what to investigate next.
7. As a coordinator, I want corrected advice to supersede outdated advice so that I can identify the current recommendation.
8. As a coordinator, I want to pause, step and resume so that I can follow an investigation.
9. As a coordinator, I want Stop to prevent further work and credit so that a late reply cannot change the outcome.
10. As a coordinator, I want a system failure distinguished from escalation so that I know when to retry.
11. As a judge, I want profiles showing identity, agent owner, permissions, capabilities, coverage, availability and standing so that I can assess each member.
12. As a judge, I want to inspect past collaborations so that current discovery is distinguishable from prior relationships.
13. As a judge, I want to change provider availability and access so that I can verify autonomous recruitment.
14. As a judge, I want to inspect the opportunity cost of rejected candidates so that I can explain why a lower-rated provider wins.
15. As a judge, I want to see a newcomer earn standing and win later work so that reputation has an observable consequence.
16. As a judge, I want to revoke access during a check so that I can verify response-time enforcement.
17. As a judge, I want to trace reports to observations so that I can distinguish publication time from observation time.
18. As a judge, I want to add 100 mirrors so that I can test whether repetition creates support.
19. As a judge, I want to add identical wording from a distinct observation so that I can test ancestry independently of text similarity.
20. As a judge, I want to apply a binding restriction so that I can verify that moving cars do not authorize buses.
21. As a judge, I want to reveal concealed common errors after evaluation so that I can distinguish policy compliance from factual correctness.
22. As a judge, I want to inspect the AI input, proposal and policy response so that I can identify the model's contribution.
23. As a judge, I want keyless replay so that I can reproduce the submission offline after setup.
24. As a judge, I want to inspect signed messages and validation results so that I can verify identity and scope checks.
25. As a judge, I want to impersonate Civic so that I can check whether its authority or standing transfers.
26. As a judge, I want to submit praise from extra accounts and repeat a receipt so that I can challenge credit allocation.
27. As a judge, I want to submit authentic westbound evidence for an eastbound task so that I can test false completion.
28. As a judge, I want legitimate controls and an uncertainty case so that blanket rejection cannot pass as a defense.
29. As a judge, I want to reset attacks independently and inspect actual effects so that previous runs cannot distort results.
30. As a judge, I want to compare partner choice, cost and outcomes across strategies so that I can assess trade-offs.
31. As a judge, I want to replay historical events without issuing work so that inspecting a result cannot award credit twice.
32. As a finalist, I want a reproducible setup and isolated policy rules so that I can explain and change behavior live.

## Implementation Decisions

### Investigation and discovery

- Use Python 3.12, uv, Pydantic, FastAPI and SQLite. Separate identity, provenance, planning, reputation, orchestration, model adaptation and evaluation. Keep transport policy outside shared network services. A CLI and HTTP API expose the same engine.
- Seed Relay, Trace, Atlas (road observation), Civic (bus authorization), Scout (temporary stop), Echo (republished reports) and Nova (new stop inspector). Keep adversaries separate. Seed inspectable verified history. Profiles never reveal answers.
- Define route requirements, shared segments, vehicle class, direction, coverage, observation age limits, crossing windows, authority and supersession rules before execution. Departure is 08:00. Riverside arrives at 08:12 and crosses eastbound at 08:05–08:08. Central bypasses the bridge and arrives at 08:28. Advice is due at 07:55.
- Model reports separately from observations. Preserve derivation, scope and both timestamps. Missing or cyclic ancestry adds no support. Comparable unresolved conflicts stay unresolved. Check overlapping restrictions independently of physical observations.
- Enumerate feasible sequences of up to two inquiries, including multi-condition providers. Filter on permission, capability, coverage, availability and contribution. Seek an eligible route first, then improve without risking a supported fallback. Break equivalent choices by relevant standing then stable internal ID. Never select by display name or registration order.
- Reassess after answers, refusal, timeout, revocation or correction. Recommend the shortest eligible route serving all stops before or at cutoff. Exclude only dependent routes. End when no timely improvement is possible. Explain uncertainty, next useful check, lost alternatives and validity. Preserve superseded advice.

### Trust and task acceptance

- Generate per-agent secrets locally. Authenticate canonical envelopes with HMAC-SHA256 using the registered sender key. Bind sender, recipient, run, message, obligation where applicable, nonce and payload hash. Reject duplicates and cross-run reuse. Check permission at discovery, assignment and acceptance. Never expose keys. The local host is trusted.
- Only an authorized issuer creates an obligation. Bind provider, scope, time, deadline and evidence requirements. Task acceptance requires independent review against authorized records outside the worker's control. An agent owner controlling several identities cannot provide independent review through those accounts.
- Keep an append-only capability ledger bounded to 0–100 starting at 50. Award +5 once per independently verified obligation with a unique credit constraint. Apply −20 for attributable false completion or impersonation and −10 for a verified fabricated praise campaign. Apply account misconduct once per incident across registered capabilities. Record before, after and reason. Do not penalize the victim, honest uncertainty, disagreement, accurate copies or changed conditions. No credit for praise, unsupported guesses, duplicates or late results.
- Separate authenticated test-session attribution from claimed identity. Unknown offenders remain unattributed. Check the actual effect on authority, ranking, eligibility, credit and protected accounts. Report defense passed, defense failed or execution error. Never treat a crash as a pass.

### Execution and AI

- HTTP operations create and inspect runs, change scenario inputs and permissions, advance, pause, resume, stop, retrieve ordered events and ledger entries, reset isolated cases, execute attacks and controls, and run comparisons. Return stable IDs, simulated time, remaining budget, state and explicit reasons. Keep evaluator truth outside all agent-visible responses.
- Model ready, interpreting, investigating, discovering, awaiting response, verifying and reassessing states. Distinguish recommended, escalated, stopped and failed outcomes. Serialize Stop against result commits. Cancel pending work where possible, audit late replies without advancing decision state, and require explicit authorization for a fresh run. Replay is read-only.
- Default to genuine recorded model interpretations and follow-up proposals keyed by exact input and prompt version. Inspect prompt, model, structured response and validation. Optional live OpenAI or Gemini mode uses environment credentials only when explicitly enabled. Never incur charges during judging. Unmatched inputs require a clearly disclosed conservative fallback or an authorized live run. Never replay a final decision as model output.
- Deterministic rules govern permissions, evidence, planning, deadlines and credit. Surface invalid proposals and corrections. Keep hidden facts separate until evaluation.

### Judge experience

- Follow the approved V4 light Sim workspace and n8n graph. Use React 19, strict TypeScript, Vite, Tailwind v4, Radix-backed shadcn primitives, React Flow, Zustand, Lucide and local Geist fonts. Use white surfaces, subtle gray borders, dotted canvas, colored vector icon tiles, reputation badges, coral Execute and separate red Stop.
- Provide Network, Attack Lab and Compare. Use a left scenario rail, stable seven-member constellation, right inspector and collapsible Logs. Distinguish historical, candidate, active, verified and rejected connections with line styles, labels and motion. Never allow manual partner wiring. Keep selection separate from execution.
- Drive canvas, timeline, evidence, messages and reputation views from the same ordered events. Support step, pause, replay speed, reduced motion and keyboard access. Preserve inspection during new events. Target 15 seconds for a paced reference run and 5–8 seconds for a changed-case rerun.
- Preserve the previous result when changing a cutoff. Start controlled comparisons from the same snapshot. Persist earned history only for intentional continuation. Keep provenance edits isolated until explicitly promoted to a fresh run.
- Group mirrors with inspectable individual records. Show reports, recorded origins and qualifying observations. Give attacks an Input, Checks and Output inspection view with before-and-after effects. Comparison cells show disposition, provider, cost and metric-specific details.

## Testing Decisions

Use the public HTTP API as the primary test boundary. Drive requests from clean fictional fixtures and assert observable responses, event order, ledger changes and outcomes. Avoid private method assertions, direct database setup for verdicts and animation timing as proof of correctness. No existing application test suite was found. The PRD acceptance examples provide the behavioral precedent.

| Acceptance | Observable check |
|---|---|
| AE1 | At 08:30 with one inquiry, recruit Scout and recommend Central at 08:28 after positive evidence. Riverside remains unresolved. |
| AE2 | At 08:20 escalate with two gaps and one inquiry. Existing authorization selects Atlas. Existing physical evidence selects Civic. A combined provider or two timely inquiries restores feasibility. |
| AE3 | Ambiguous language and moving cars cannot lift a bus restriction through 08:06. |
| AE4 | Three stale copies become 103 reports with one origin and zero current observations. A current distinct observation with identical wording yields 104 reports, two origins and one qualifying observation. Binding restrictions persist. |
| AE5 | Missing and circular ancestry add no support. Concealed common error can pass policy and fail factual evaluation. |
| AE6 | Verified work changes a future equivalent choice. Revocation invalidates a pending answer. Reconsider Nova if feasible. |
| AE7 | When both qualify, choose Riverside. A new restriction supersedes advice. Central survives only if unaffected. |
| AE8 | Exhausted timeout produces supported fallback or escalation. A system fault produces a failed run. |
| AE9 | Stop a pending check, deliver a valid late reply and observe no delegation, advice, credit or restart. |
| AE10 | Impersonation transfers no authority and preserves Civic's score. Check attributable and unknown offenders. |
| AE11 | Five aliases and a repeated receipt improve neither credit nor selection. A fresh verified obligation earns +5 exactly once. |
| AE12 | Reject westbound completion for eastbound work and deduct 20. Honest uncertainty changes standing by zero. |
| AE13 | Rename and reorder the roster without changing the unique suitable choice. Change permission and observe replanning. |
| AE14 | Rehearse clean setup, keyless normal run, individual attacks, result reconciliation and a timed live policy change. |

Run legitimate controls for Civic authentication, new verified work and matching eastbound evidence. Test both isolated and Run All paths. Verify replay cannot mutate standing.

Compare the network with report majority, highest eligible reputation, capability only, independent-source preference and an equal-access centralized dispatcher. Execute all six strategies on normal cutoff, tight cutoff, authorization known, physical status known, duplicate reports, irrelevant high standing, revoked access and concealed common error. Hold time, permissions, costs, available evidence and initial history constant. Report all 48 outcomes with raw counts and denominators, including ties, policy compliance, factual correctness, invalid advice and missed feasible recommendations.

Use Playwright at 1440×900 and 1920×1080 across all workspaces including Provenance. Check legibility, edge routing, selection, Stop, reset and consistency with HTTP results. Rehearse a 15-minute code change with a failing behavioral example, changed policy and passing regression checks.

## Out of Scope

Real dispatch, external contact, spending, public posting, real identities, open registration, general route generation, continuous monitoring, learned reputation, manual workflow wiring and exhaustive planning beyond two inquiries. The simulation does not defend against a compromised host, stolen keys or all colluding authorities. Recorded ancestry cannot prove independence.

## Further Notes

Freeze features by Dec 28 at 15:00 IST for the 19:00 IST submission deadline. Provide working code, setup and attack instructions, a short demo of collaboration and all three attacks, and one page covering design, observed outcomes, omissions, the origin of provenance-aware recruitment and AI use including errors and corrections. Keep credentials out of the package. All outcomes above are acceptance targets pending execution.
