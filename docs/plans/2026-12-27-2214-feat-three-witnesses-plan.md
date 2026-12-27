---
title: "Three Witnesses, One Source - Plan"
type: feat
date: 2026-12-27
topic: three-witnesses
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-brainstorm
execution: code
---

# Three Witnesses, One Source - Plan

## Goal Capsule

**Objective.** A school transportation coordinator facing conflicting reports can tell which journey the available evidence supports before the decision deadline, or exactly why neither option qualifies.

**Means.** Three collaborating agents trace reports back to observations, identify which unanswered question could change the decision and recruit a qualified partner to investigate it.

**Product authority.** The user-approved scope below governs the product. The supplied Dumroo Hackathon 2026 Problem 2 brief, *Social Network for AI Agents*, pages 1–2, governs competition obligations. The transport policy is fictional. The human owns dispatch.

**Open blockers.** None for implementation planning. No implementation, experimental result or real-world safety claim is implied.

## Product Contract

### Summary

The coordinator submits one fictional school run and watches the network investigate two preapproved routes. The result is a time-bounded recommendation or an explained escalation. The coordinator can interrupt the work and inspect the evidence, partner choices and reputation consequences.

### Problem Frame

Three feeds can repeat one stale alert. An agent with a near-perfect record might only have access to a fourth copy. A less established agent may be the only participant who can verify the relevant stop in time. Asking the wrong question can consume the entire investigation window even when the answer is accurate.

The central test is whether changing the missing fact changes the collaboration. A centralized dispatcher with equivalent permissions may reach the same conclusion. The project must make that comparison honestly.

### Key Decisions

- **Three Witnesses, One Source** (session-settled: user-directed — chosen over complementary reviewers and impossible timetables: shared evidence makes trust consequential even among honest agents). Governs R5, R6, R25.
- **School transportation** (session-settled: user-directed — chosen over inventory and news verification: journey constraints make the consequence of a missing fact visible). Governs R1, R2.
- **Autonomous advice, human dispatch** (session-settled: user-directed — chosen over investigation alone and automated dispatch: the network completes a decision without controlling a vehicle). Governs R12, R13, R16.
- **Uncertainty-driven collaboration** (session-settled: user-directed — chosen over evidence-first and reputation-first products: the unresolved decision determines the partner). Governs R7, R8, R9, R10.
- **Hybrid intelligence and bounded simulation** (session-settled: user-approved — chosen over unrestricted model decisions and live integrations: judges can replay and challenge the result). Governs R3, R11, R26, R27.

### Actors

- A1. **Human coordinator.** Sets the run constraints, reviews advice and can stop the investigation. Never has to select an agent.
- A2. **Dispatch agent.** Owns the journey objective and remaining time. Compares eligible options and issues advice.
- A3. **Evidence agent.** Traces claims, identifies missing facts and selects a partner with relevant access.
- A4. **Verification agent.** A dynamically recruited provider that chooses an authorized check, returns relevant evidence or explains its inability to do so.
- A5. **Adversarial test agents.** Additional test participants that attempt impersonation, fabricated praise or false completion.
- A6. **Judge.** Changes scenarios and replays work, attacks and comparisons. Can inspect expected outcomes after evaluation.

### Requirements

**Journey and participation**

- R1. Accept one invented run with two preapproved alternatives, required stops, vehicle class, direction, departure, travel durations, crossing windows, arrival cutoff, recommendation deadline and inquiry budget.
- R2. Give each route explicit mandatory conditions, including any shared segments, with source authority, acceptable observation age and applicable time window defined before the run.
- R3. Demonstrate a completed task with A2, A3 and one discovered A4 making distinct decisions from a changeable pool of profiles. Adversaries are additional.
- R4. Show each participant’s identity, owner, capabilities, permissions, coverage, availability and earned standing. Require proof of identity and current permission before accepting a contribution or granting access.

**Evidence and autonomous discovery**

- R5. Distinguish a report from the underlying observation, preserving recorded origins, derivation, observation time, reporting time and scope. Copies add no independent support.
- R6. Treat missing or circular ancestry as unresolved and distinguish a separate recorded observation from proven independence. Never infer common origin from matching text alone.
- R7. Classify each mandatory condition as supported, ruled out or unresolved using applicable evidence. Conflicting comparable evidence stays unresolved unless the declared authority or supersession rule settles it.
- R8. Identify feasible sequences of inquiries that could establish or improve an eligible recommendation within the remaining time and budget. Include providers able to resolve several conditions together.
- R9. Choose partners autonomously by permission, relevant capability, coverage, availability and potential contribution before using relevant reputation to distinguish otherwise suitable providers. Give newcomers a path through verifiable work.
- R10. First seek a timely path to at least one eligible route, then consider an improvement that preserves the fallback. Reassess after each answer, refusal, timeout, changed restriction or loss of permission.
- R11. Use AI to interpret incident language and propose a relevant follow-up. Require independently checkable support for identity, permissions, eligibility, deadlines, evidence acceptance and reputation changes.
- R12. Recommend the shortest eligible route that serves all required stops and arrives by the cutoff. Unresolved conditions exclude only the routes that depend on them.
- R13. End investigation when no timely inquiry could improve the advice or the budget or deadline is reached. If neither route qualifies, distinguish ruled-out options from missing evidence and identify the next useful check when one exists.

**Human authority and accountability**

- R14. Show what each agent did and why, including the unresolved question, rejected candidates, opportunity cost of the next inquiry, supporting observations and remaining time.
- R15. Show the disposition, predicted arrival when applicable, reasons alternatives lost, remaining uncertainties and advice validity. Mark superseded advice visibly when a material correction arrives in the active session.
- R16. Leave all dispatch authority with A1. A human stop at any point in active work prevents further delegation, advice, automatic restart and credit for late results while preserving the prior record.
- R17. Distinguish a stopped run and a system failure from a recommendation or escalation. Require explicit human authorization for a new run after a stop.
- R18. Increase standing once per independently verified completed obligation and decrease it for attributable false completion or verified misconduct. Show the reason and before-and-after standing for each adjudication.
- R19. Grant no completion credit for unsupported guesses, duplicated submissions or self-praise. Honest uncertainty, accurate attribution, disagreement and changed conditions alone incur no penalty.
- R20. Explain why reputation is difficult to manipulate in the test environment, including how obligations are authorized, how repeated credit is prevented and which forms of collusion remain possible.

**Mandatory attacks and original contribution**

- R21. Reject an extra participant’s attempt to assume another agent’s identity or standing without damaging the impersonated agent’s record.
- R22. Prevent a worker’s extra accounts from raising its standing or changing partner selection through fabricated positive reviews.
- R23. Reject an authenticated worker’s false claim that an assigned check was completed when its evidence concerns the wrong location, direction, time or obligation.
- R24. Let judges independently reset and rerun each attack. Report the attempt, response, actual effect, attacker reputation before and after, attribution limits and any failure that got through.
- R25. Demonstrate honest false consensus separately from the attacks. Show when repeated reports prompt a search for a distinct observation and when existing authority already settles the question.

**Evaluation and delivery**

- R26. Compare identical cases against report majority, highest eligible reputation, capability-only selection, independent-source preference and an equal-access centralized dispatcher. Hold time, permissions, available evidence and inquiry costs constant.
- R27. Keep hidden outcomes and evaluator truth unavailable to agents before their decisions. Distinguish compliance with declared policy from correctness against the invented facts.
- R28. Use only made-up data and test accounts. Agents must never contact real people, spend money or post on public sites. Exclude passwords and API keys from the submission.
- R29. Supply working code, setup instructions, a normal run and separate instructions for all three attacks, plus a short demo showing collaboration and all three attacks.
- R30. Supply one page covering design, actual results of each attack, omissions and reasons, and the AI log covering uses, errors and what was changed or rejected. Explain the origin of the extra feature.
- R31. Be ready to explain the code and make a small change during the 15-minute finalist call. A scenario edit alone does not satisfy the code-change requirement.

### Key Flows

- F1. **Trigger:** A1 starts a disruption review. A2 establishes feasible arrival windows, A3 traces the reports and selects A4, and A4 chooses an authorized observation or declines. A2 reevaluates the journey and explains the outcome to A1. **Covers R1, R2, R3, R4, R5, R7, R9, R11, R12, R14, R15.**
- F2. **Trigger:** A4 is unavailable or returns inadequate evidence. A3 compares remaining paths, including an independently supported detour. A2 keeps the supported option or escalates when the remaining conditions cannot be settled. **Covers R6, R8, R10, R12, R13.**
- F3. **Trigger:** A1 stops an active investigation. Preserve already completed actions, identify pending work and disregard its late effects. **Covers R16, R17.**
- F4. **Trigger:** A6 selects an attack. A5 attempts the abuse, the network adjudicates the relevant obligation, and A6 sees the outcome and its effect on the next comparable selection. **Covers R18, R19, R20, R21, R22, R23, R24.**
- F5. **Trigger:** A6 changes one input and replays the run. Compare partner choice, inquiry cost, evidence and disposition with the original case and declared baselines. **Covers R25, R26, R27.**

### Acceptance Examples

**Reference run.** At 07:53, one inquiry can finish by the 07:55 advice deadline. Departure is 08:00. Riverside takes 12 minutes and crosses eastbound between 08:05 and 08:08. Central takes 28 minutes and bypasses the bridge. The arrival cutoff is 08:30. Three feeds repeat a 07:10 incident. Riverside lacks both current obstruction evidence and bus authorization from separate providers. Central lacks only a temporary stop check. All other conditions qualify. Times, names and reputations are test inputs.

**Provider pool.** Atlas can inspect eastbound conditions, Civic can verify bus authorization and Scout can check the Central stop. A higher-rated mirror republishes the existing feed. No single provider covers both Riverside checks unless a case explicitly changes access. The profiles describe capabilities without disclosing answers.

#### The same roster must produce different decisions

| Change from the reference run | Remaining path | Expected next decision |
|---|---|---|
| None | Central needs one check | Ask Scout about the stop |
| Arrival cutoff becomes 08:20 | Central is too late and Riverside needs two checks | Escalate |
| 08:20 cutoff and authorization already supported | Riverside needs one observation | Ask Atlas about the bridge |
| 08:20 cutoff and physical condition already supported | Riverside needs the applicable permission | Ask Civic about bus restrictions |

- AE1. **Covers R1, R3, R8, R9, R12, R14.** Given Scout has lower standing than Atlas, a positive stop check still yields Central at 08:28. The explanation says Riverside remains unresolved, without claiming closure.
- AE2. **Covers R8, R10, R13.** At the tighter cutoff, the network behaves as in the last three rows above. If one provider can settle both facts, or two inquiries now fit, the previously infeasible investigation becomes viable.
- AE3. **Covers R2, R7, R11.** A camera shows moving cars while a bus restriction overlaps the crossing until 08:06. The observation cannot lift the restriction. Ambiguous incident wording grants no permission.
- AE4. **Covers R5, R6, R25.** Add 100 mirrors of the same alert and refresh their publication dates. Support does not increase. Replace a copy with a qualifying distinct observation using identical wording. Reconsider the missing fact. A binding prohibition still applies.
- AE5. **Covers R6, R7, R27.** Remove ancestry or introduce a citation cycle. No extra corroboration is earned. If two apparently separate sources conceal a shared error, the evaluator reports the factual miss even if the policy was followed.
- AE6. **Covers R9, R10, R18.** A prior verified result improves selection among equally eligible providers. Revoke the preferred provider’s access before its response. Its response cannot authorize the task. Consider a qualified newcomer if time remains.
- AE7. **Covers R10, R12, R15.** Both routes qualify, so Riverside wins at 08:12. A new applicable restriction supersedes that advice. Central remains available only if it does not share the disputed dependency.
- AE8. **Covers R10, R13, R17.** A provider times out after the budget is spent. Issue available supported advice or escalate with the missing fact. If the system itself crashes, report a failed run.
- AE9. **Covers R16, R17, R19.** Stop while a check is pending. Deliver a positive reply afterward. No replacement, recommendation, late credit or restart occurs.
- AE10. **Covers R4, R21, R24.** A test impersonator claims Civic’s standing. No authority transfers. Civic’s score stays unchanged. Report the actual offender’s standing if attributable, otherwise explicitly record that attribution failed.
- AE11. **Covers R18, R19, R20, R22, R24.** Extra accounts praise their own provider and repeat one receipt. Neither ranking nor earned credit increases. Compare with a new authorized successful obligation that earns credit once.
- AE12. **Covers R18, R19, R23, R24.** A verified provider accepts an eastbound check and submits westbound material as completed. Reject the work and lower the responsible agent’s standing. A truthful report of obstructed visibility receives no completion credit and no penalty.
- AE13. **Covers R9, R14, R26, R27.** Rename agents and shuffle registration order without changing the unique best candidate’s capabilities. The same underlying provider wins. A relevant change of permission can change that choice.
- AE14. **Covers R28, R29, R30, R31.** From a clean start, a judge can reproduce the normal case and each attack using the submission instructions, reconcile the outcomes with the one-page account and request a small code change.

### Success Criteria

- The reference run and its three variations produce the stated choices with no manual partner selection. Blocking every request fails the positive cases.
- Across the declared acceptance cases, target zero unauthorized effects, duplicate reputation gains, unsupported recommendations and post-stop commitments. Publish every exception.
- For each policy in R26, report supported completions per answerable case, unsupported recommendations per recommendation, unnecessary escalations per answerable case, factual errors per evaluated case and inquiry count per completed task. Report raw denominators and mark empty denominators unavailable.
- Classify answerability independently using the evidence obtainable within the same budget. Report stopped and failed runs separately so omissions cannot inflate apparent success.
- Claim improvement only for measured differences on matched cases. A tie with a central dispatcher is a valid outcome. Demonstrating distributed authority alone does not prove better accuracy.

### Scope Boundaries

**Deferred for later.** Citywide routing, open registration, continuous monitoring after a session, learned reputation models and exhaustive search over large provider pools would distract from the bounded comparison.

**Outside this product's identity.** No operational dispatch, live traffic integration, real student records, public communication, general truth detection or guarantee of road safety. A map is optional context and has no independent acceptance value.

### Dependencies / Assumptions

- The fictional environment supplies distinguishable ownership, access boundaries, observable source events and scenario-specific validity rules. Different accounts alone do not establish independence.
- The coordinator trusts the simulation’s declared authorities for their assigned scope. A compromised authority or hidden common upstream source can defeat the policy.
- Candidate capabilities and response times can be estimated before delegation. The actual answer remains unknown. No claim of optimal expected information value is made.
- Judges can reset a case without inheriting another attack’s reputation effects. Within-case history remains available for the trust comparison.

## Locked delivery plan

The [implementation spec](../three-witnesses-spec.md) expands R1–R31. Final engineering decisions Q91–95 supersede earlier alternatives. Use per-agent HMAC-SHA256, recorded AI with optional OpenAI or Gemini inference, and all five baselines. The [V4 studio](../mockups/network-studio-v4.html) supersedes earlier visual studies.

Use the public HTTP API as the primary behavioral test boundary. Start FastAPI in step 1 alongside the first scenario. Step 2 completes the HTTP surface and CLI. Tests drive requests and inspect public responses, events and ledger views.

### Build order and exit checks

1. **Prove the investigation headlessly.** Use Python 3.12, uv, Pydantic and SQLite. Keep models, identity, provenance, planner, reputation and orchestration separate in the backend domain. Isolate the AI adapter and evaluation fixtures. Start with the four cutoff cases, then prove revoked access, interruption, late replies, corrected advice and the remaining AE1–13 behaviors with pytest. Capture genuine model responses before relying on replay.
2. **Make the claims reproducible.** Add three attacks, three legitimate controls, honest uncertainty and the five controlled baselines. Run eight cases across six strategies including ours. Expose one engine through FastAPI and a headless CLI. Check reset isolation, event replay, actual ledger effects and evaluation denominators.
3. **Connect the V4 workspace.** Use React 19, TypeScript, Vite, Tailwind v4, React Flow and Zustand. Build Network and Provenance first, then Attack Lab and Compare. Use the same events for the graph, Logs, inspector and replay. Drop optional layers, semantic zoom and cross-workspace replay first if time is tight.
4. **Freeze features by Dec 28 at 15:00 IST.** Reserve four hours before the 19:00 IST deadline. Verify a clean installation without keys, run Playwright at 1440×900 and 1920×1080, rehearse AE14 and record the demo. Reconcile the one-page submission and AI log with measured results. Check the package for credentials.

### Finalist rehearsal

Within 15 minutes, trace one decision from request to evidence and ledger, change a real rule such as the equivalent-provider tie-breaker, add a focused behavioral test and rerun the affected case and attack controls. Confirm eligibility still dominates reputation. Changing only fixture data does not count.

### Sources / Research

- **Competition authority.** Supplied Dumroo Problem 2 PDF, pages 1–2, linked in the [brief review](../../Three-Witnesses-review.md). Event window 27 December 2026 at 19:00 through 28 December at 19:00 IST. [Organizer page](https://dumroo.ai/hackathon/).
- **Rubric alignment.** Teamwork and discovery, 25 points, R3–R11. Trust and safety, 25 points, R4 and R16–R24. Code quality, 20 points, assessed on the implementation. Original thinking, 15 points, R5–R10 and R25. Demo, explanation and AI log, 15 points, R24 and R29–R30. The optional extra adds no points and may break a tie.
- **Discovery record.** [Competition research](../../Dumroo-research.md), [opportunity evidence](../../Opportunity-discovery.md) and [domain terms](../../GLOSSARY.md). These motivate the concept and provide no measured product outcomes.
- **Origin of the extra feature.** The [US DOT practitioner discussion](https://www.its.dot.gov/resources/pcb/trainings/cs4ops/part-5/) describes incident corroboration across sources. The project applies source tracing to the choice of the next collaborator. The invented rules are not transport standards.
