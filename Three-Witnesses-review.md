# Three Witnesses, One Source | Brief and assumption review

27 December 2026 · Brainstorm working notes · No implementation decisions or test results

**Chosen direction.** Dumroo Problem 2, a network that recognizes when multiple reports rely on one observation and changes which partner it seeks next. School transportation is the chosen scenario. All locations, run times, restrictions, accounts and observations are fictional. The network advises a dispatcher in a simulation. No real routing or contact occurs. The PDF remains the controlling source.

## What the two-page brief actually asks for

Source — [Dumroo Problem 2, supplied PDF](C:/Users/Yashwanth/.t3/userdata/attachments/fc5ba7f7-11b1-49f6-9ebd-1b63f6047b7e-c83aa2c9-e4d3-4db2-b868-5de1e150a0d6-pdf.pdf). Window 27 Dec 2026 19:00 to 28 Dec 2026 19:00 IST. The right column proposes evidence a reviewer could inspect. It adds no official requirements.

| Brief | What would convince a skeptical judge |
|---|---|
| p1 · Agents prove identity. Profiles show capabilities, owner and permissions. | A self-declared name cannot borrow another agent’s authority. A real identity can still lack permission for a particular action. |
| p1 · Autonomous discovery | Change who has access to a fresh observation. The agent changes partners or explains why none qualify. No human picks a winner. |
| p1 · Three cooperating agents finish one real task. Malicious agents are extra. | A concrete usable result exists in an ordinary run. Each participant contributes a decision or fact unavailable to the others. The three reports are evidence, not the team. |
| p1 · Gain and lose reputation, explain resistance to cheating | Show a justified gain and loss, then repeat discovery. Explain why an unverified review, a duplicated job or a copied fact cannot earn another reward. |
| p1 · Human control | A person can inspect decisions and reasons, interrupt work at any point and see what already happened. A pending reply cannot silently finalize a stopped task. |
| p1 · Scope and optional extra | Explain omissions. Give the provenance idea’s origin if claimed as the bonus. Bonuses add zero points and may break close ties. |
| p2 · Impersonation | An extra test agent claims another’s reputation. Show attempted identity, attributable identity if known, response and actual reputation consequences. No blame by display name. |
| p2 · Fake reviews | Extra accounts praise their own worker. Show whether the worker’s standing or selection changes. This is distinct from copying an incident report. |
| p2 · Bad work | A real, authorized worker accepts a task and returns a false or poor result as complete. Include a believable wrong answer, even from an agent in good standing. |
| p2 · Each attack runnable by judges | Separate setup and rerun instructions. Record attempt, response, bad agent reputation before and after, any unauthorized effect and any failure that got through. Explain unchanged scores too. |
| p2 · Submission | Working code and setup, short demo of teamwork and all attacks, one page covering design, each actual attack result, omissions and reasons, AI use, mistakes and corrections or rejected advice. Keep results blank until observed. |
| p2 · Rules and final | Only test accounts and invented data. No real contact, expenditure, public posting by agents, passwords or API keys in submission. AI tools allowed. Finalists explain and change code in a 15-minute live call. |

Scoring is 25 teamwork and discovery, 25 trust and safety including attacks, 20 code quality, 15 original thinking and 15 demo, explanation and AI log. There is no separate provenance score.

## The decision under examination

**Settled authority — B, autonomous recommendation.** The network owns the investigation and returns one explained recommendation or a justified escalation. A human retains all dispatch authority. The system never starts a journey, contacts anyone or commits a vehicle, even in the demonstration. Stopping the investigation is distinct from rejecting its advice.

**Settled direction — C, uncertainty-driven collaboration.** The unresolved decision determines which question an agent asks next and which collaborator it seeks. Evidence lineage identifies what remains unsupported. Reputation helps select among eligible partners. Neither a source diagram nor a trust ranking is the final product.

A simulated dispatcher has a scheduled school run. A disruption could affect a particular direction of travel during the bus’s crossing window. Which preapproved option, if any, does the evidence support recommending before the decision deadline? A delay estimate matters only among eligible options. There is no claim that a road is safe in the real world.

**What changed after reviewing the inventory example.** A fresh observation can describe physical conditions while saying nothing about authorization for this bus. Five cars crossing a bridge does not cancel a restriction on buses. An empty road does not establish closure. An old closure repeated today is still an old observation. These distinctions decide who should be recruited next.

### The centralized alternative

Give a central dispatcher the same reports, directory, permissions, rules, time and number of requests. It can deduplicate reports, query a provider and choose a route. There is no basis for claiming agents must beat it. The defensible claim is narrower. Under separate owners, a participant may be able to check a fact locally without handing over all records or decision authority. Discovery matters when the next useful fact varies across runs. If a single authoritative source always answers the full question, use it as the baseline and concede the simpler approach wins.

**Remove-one-role test, proposed.** The dispatch agent knows run constraints and compares candidate plans. An evidence agent traces reports and states the unresolved question. A provider agent can perform or decline an authorized check using its own local records. Each must make a consequential choice. If the provider only echoes a prewritten value, or the dispatcher always calls the same verifier, the demo has not shown meaningful autonomous discovery. A service returning data is not automatically an agent.

Three participants and three reports are different counts. Let an evidence agent choose among eligible providers, including a highly rated mirror, a relevant independent observer and a restriction authority. A typical challenge run needs just one of these providers as the third collaborator. Ineligible profiles do not count as participants. If the first evidence settles the case, avoid inventing a redundant call merely to hit three. Show the complete three-way collaboration on a genuinely unresolved run.

### Worked counterexample — same reports, different partner

All times below are illustrative and local. Advice is due at 07:55 for an 08:00 departure. The 12-minute Riverside run would cross the eastbound bridge between 08:05 and 08:08. The 28-minute Central run bypasses the bridge. Both are fictional, preapproved and serve the same stops. The alternative must independently satisfy the run constraints.

| Situation | What remains unknown | Proposed response |
|---|---|---|
| Three apps repeat a 07:10 report of a stalled vehicle. One app refreshed at 07:58. | Has the obstruction cleared? | Seek an eligible observation of that segment and direction. Preserve the original observation time. |
| Same three apps report a bus restriction in force until 09:00. A camera shows moving cars. | Has the issuing authority amended the restriction? | Seek a relevant authoritative update. Car movement cannot lift the restriction. |
| A verified restriction message already covers the crossing window. | Is the alternate route eligible? | Exclude the restricted route in the simulation. Evaluate the fallback rather than buying another vote. |
| A fresh report applies only to westbound traffic. | Eastbound status is unresolved. | Ignore the mismatched observation for this decision without accusing its author. |
| The restriction expires at 08:06. | Does it overlap the 08:05–08:08 crossing window? | Part of the window is covered. Do not assume a later crossing or silently change departure time. |
| Evidence conflicts and nobody responds by the deadline. | Whether the primary route qualifies. | Use an independently supported fallback if policy permits. Otherwise escalate with the unresolved fact and reason. |

### Hidden assumptions and falsification tests

| Assumption | Change a judge can make | Failure signal |
|---|---|---|
| Popularity is evidence | Add 100 mirrors of one alert. | More support or a changed decision solely due to copies. |
| Similar text means copied evidence | Add separately recorded observations with identical wording. | Genuine new evidence is silently merged by wording alone. |
| Different accounts mean independent sources | Give two unrelated owners the same upstream record. | Two contributions credited for a single event. |
| All provenance is visible | Remove a source link or hide common ancestry. | Unknown origin treated as independent. Unobservable deception must be disclosed as a residual limitation. |
| Signed identity establishes truth | Let an authenticated worker misstate a recorded observation. | Identity alone makes the report acceptable. |
| A trusted agent is always the right partner | Move the highest-rated agent outside the relevant area or give it a copied feed. | The agent wins despite lacking relevant access. |
| A new worker is unreliable | Give a newcomer the only relevant check. | No path to participate even with independently verifiable evidence. |
| Disagreement deserves punishment | Move the observations to different times or directions. | A truthful observer loses reputation without a breached obligation. |
| Repetition is malicious | An honest agent cites its original source accurately. | The agent is punished for attribution or rewarded as a fresh observation. |
| A majority is always useful | Supply two independent mistaken observations. | Claiming factual certainty solely from source count. Score the factual error even if the policy was followed. |
| A detour is automatically valid | Withdraw clearance for the fallback or remove a required stop. | The system blindly selects the next fastest route. |
| Refusing everything is safe performance | Supply complete, uncontested evidence on a feasible run. | The network still refuses and reports success. |
| The state cannot change after a decision | Deliver a relevant amendment before the simulated departure. | A withdrawn recommendation remains current. |
| Human stop equals one agent timing out | Stop the entire run with a reply pending. | Automatic rerouting, a late commitment or a reputation reward completes the stopped run. |
| The AI is doing meaningful work | Replace agents with a fixed sequence of lookups. | Same partner, same questions and same reasoning across all interventions. |

### Three required attacks, kept distinct from the provenance demonstration

1. **Impersonation.** An extra actor claims the identity of a restriction authority. Show whether the claim was accepted and why. Protect the impersonated party’s reputation. Do not invent an attributable attacker when identity is unknown.
2. **Fake reviews.** Extra accounts praise a provider with no verified completed assignment. Compare partner choice and reputation before and after. Separately test whether repeated credit for the same assignment is possible. Copying an incident report is a different event.
3. **Bad work.** A properly identified provider accepts an eastbound check and claims completion using westbound material. The mismatch is independently checkable. Contrast with an honest report that visibility was insufficient. Do not equate every uncertain conclusion with misconduct.

Each run needs the attempted action, response, accepted or blocked effect, reputation before and after with reason, and any failure that escaped. Demonstrate positive trust earned on legitimate work and a subsequent choice influenced by that trust among equally eligible candidates. Reputation must never expand a provider’s permissions.

### What would count as evidence of value?

Use identical synthetic incidents and budgets for report majority, highest-reputation eligible routing, a central dispatcher with equal access and the proposed network. Keep evaluator truth out of agents’ inputs. A policy-compliant recommendation can be factually wrong. Measure both.

- Count unsupported recommendations among all recommendations and justified recommendations among answerable cases. Report counts and denominators, including unanswered runs.
- Track extra inquiries, new decision-relevant observations, deadline misses, unnecessary detours and cases where the next partner changes for the right reason.
- Repeat comparisons on scenarios with different names, report order, identifiers and provider availability. Count any gain from duplicate praise or mirrors.
- Under a human stop, record accepted actions after the stop and any preexisting commitments. A good animation alone proves nothing.
- The claim fails if a central equal-access baseline always matches the outcome more cheaply and the network demonstrates no separate authority, adaptation or collaboration benefit. Acknowledge that result rather than weakening the baseline.

### Recommendation policy under challenge

This is a proposed test policy for invented records, not real transport guidance. The PDF leaves the policy open. Before the decision deadline, show investigation progress and uncertainty. At the deadline, a run ends with advice, an explicit escalation, or a human stop. A crash or timeout with no explanation is a system failure, not a successful escalation.

1. Treat the incident report, the status of a segment and the eligibility of a complete route as separate conclusions. Discrediting a closure report does not establish that a route qualifies.
2. Consider only options meeting the stated stops, vehicle restrictions, route-specific evidence rules and any hard arrival deadline. An unresolved fact disqualifies every route that depends on it, including shared segments. It need not block unrelated routes.
3. Ask for the missing fact that could change the recommendation. If a provider confirms a road is clear but cannot establish whether a bus restriction applies, the permission question remains open. Additional copies cannot substitute for missing authority.
4. Prefer the shortest supported route among eligible options, subject to the user's decision about the fallback below. If none qualifies, escalate with the missing or conflicting fact, affected options and the next useful check. With all alternatives ruled out by known facts, explain that finding instead of seeking redundant evidence.
5. Show why the selected route qualifies, why alternatives lost, observation times, unresolved facts and when advice expires. On a material correction during an active session, mark old advice superseded. A human stop ends further autonomous work. History remains inspectable. Do not imply continuous monitoring after the session.

### Decision cases for a judge to change live

Use the same scheduled departure and a fictional hard arrival cutoff of 08:30 unless changed. The proposed outcomes below assume independently supported fallback is permitted. No results have been measured.

| One change | Proposed outcome | What the case tests |
|---|---|---|
| Both routes meet all requirements | Recommend Riverside, expected arrival 08:12. | The network can complete a positive task. |
| Riverside remains unresolved. Central independently qualifies. | Recommend Central, arrival 08:28. Do not describe Riverside as closed. | Separate uncertainty from adverse evidence. |
| Tighten the hard cutoff to 08:20 in the preceding case | Escalate. Central misses the cutoff, Riverside lacks support. | One constraint flips the outcome without changing trust scores. |
| The disputed segment is on both routes | Escalate unless the shared dependency is resolved. | A second route name does not imply an independent fallback. |
| One agent copies a report 100 times | No extra support, no route change and no extra task credit. | Detect amplification without punishing accurately attributed copying. |
| A restriction covers only buses and a current observation shows cars crossing | Continue to exclude Riverside while the restriction applies. | Do not confuse observed movement with permission. |
| The only eligible observer is new | Consider its verifiable evidence under the same rules. | Reputation cannot permanently exclude newcomers. |
| The verifier fabricates a fresh observation while Central remains supported | Reject the claimed evidence, adjudicate the worker separately, and still recommend Central. | The attack result and the transport decision are independent. |
| A supervisor stops the run before the verifier returns | Stopped, no recommendation, no automatic replacement or credit for late results. | A deliberate stop differs from a failed partner. |

**A test of whether provenance matters.** Compare two inventories of reports with identical wording, quantity, timestamps and reporting agents. In one, all reports derive from one original observation. In the other, a separate, permitted observation is documented. Hold everything else fixed. Predeclare which evidence condition can change the next request. If neither partner choice, call count nor disposition can ever differ, provenance is decorative. If a binding restriction already settles the decision, identical dispositions are correct.

**A test of whether trust matters.** Give two providers equivalent evidence access, permissions and timeliness. Let a verified prior task outcome change their ordering. Then remove the preferred provider's relevant access. The ranking must yield to eligibility. Distinguish proven false completion, an honest inconclusive response, and a correction caused by changing conditions.

### Pressure test for C — can the next inquiry earn its cost?

Proposed scope for the hackathon. All judgments refer to invented scenarios and stipulated eligibility rules. The 07:55 deadline is a simulation clock, not an instruction to wait in real time.

At 07:53 a simulated dispatcher has time for one timely inquiry. Three reports derive from one old observation. Riverside arrives at 08:12 and Central at 08:28. Hold the reports, roster and reputation fixed. In the first two runs only the latest acceptable arrival changes.

| Run | Facts known to the team | Action with a defensible reason |
|---|---|---|
| A · Arrival by 08:30 | Riverside needs both current obstruction evidence and bus authorization, available from separate providers. Central lacks only confirmation that its temporary stop is usable. | Seek the stop specialist. A positive response enables Central. Spending the one inquiry on either Riverside condition leaves both routes unsupported. |
| B · Arrival by 08:20 | Same facts. Now Central misses the cutoff. | Escalate because no available inquiry can establish an eligible route in the remaining time. State the exact missing conditions. Do not imply both roads are closed. |
| C · Arrival by 08:20 | As B, but a valid bus authorization is already on file. | Seek a relevant eastbound observation. Given an admissible positive response, recommend Riverside. Otherwise escalate. |
| D · Arrival by 08:20 | As B, but the obstruction check is already resolved and the authorization is missing. | Seek a restriction authority. A camera cannot answer this question. |
| E · Arrival by 08:20 | As B, but one eligible provider can settle both Riverside conditions in a single inquiry. | Seek that provider. Counting missing facts is not the same as counting inquiries. |
| F · Arrival by 08:20 | As B, but enough time remains for both inquiries. | A viable chain exists even though neither inquiry can settle the decision alone. Reassess after the first response. Stop if it establishes an applicable prohibition. |

The single-inquiry limit is a stress test, not a permanent product restriction. Runs with no useful inquiry are controls. Use A, C or D with a positive result to show the three collaborators completing the task. Rehearse with different route names, swapped provider identities and an unavailable specialist. A participant that merely repeats a stored string is a weak demonstration of agency.

**Proposed stopping rule.** Preserve a supported alternative. Prefer a timely opportunity to establish the first eligible route over an inquiry that merely explains a disputed report. If an eligible route already exists, investigate an improvement only when it can finish within the available budget without losing the alternative. Stop once no reachable answer could improve the advice, the deadline is reached or a human interrupts. A confirmed adverse fact, insufficient evidence, service failure and operator stop have different meanings. An inquiry can also invalidate existing advice, including a shared assumption supporting the fallback.

**Separate permission, testimony and scoring.** A visible provider profile advertises what the provider can investigate, not the hidden answer. Eligibility is checked before reputation. Do not let the dispatcher see private observations or the test answer in advance. A provider chooses a permitted relevant check or declines with a reason. Confirmed completion earns credit once per attributable obligation. An independently demonstrated false completion can lose it. A later change in conditions must not retroactively turn an honest observation into misconduct. A good answer produced without the claimed check earns no inspection credit.

**Evidence of real agency.** A judge should be able to ask why this inquiry beat the next-best one, who was eligible, what alternative outcomes could have changed the advice and why the investigation ended. Show decision factors and observed events, not private reasoning or fictional dialogue. A model can interpret messy incident text or propose relevant questions. Authority, deadlines and reputation consequences must be independently checkable. Ambiguous language cannot silently create permission. The PDF does not mandate a particular model.

**Strongest negative control.** Compare C to a central dispatcher with the same capabilities, source access rules, clock and inquiry budget. Also compare to a cheaper policy that simply asks about the fastest route first. If C wins only because the baselines lack information or time, discard the result. If the central policy ties C, do not claim superior intelligence. Demonstrate actual delegation and differentiated authority instead.

**Scope exclusions proposed for confirmation.** Two preapproved fictional routes, one journey and a small changeable provider pool are enough. Avoid citywide optimization, hidden-source detection claims, self-training trust models, general-purpose traffic prediction, autonomous dispatch and any public integrations. Prioritize changed partner choice and reproducible attack outcomes over a map.

### Scope still open

The team has chosen the agent track, provenance concept, school transportation, autonomous advice with human dispatch authority, and uncertainty-driven collaboration. The specific scenario limits, fallback, time rules, authority and reputation policy above are proposals for scope confirmation. The PDF specifies none of these simulation details.

## Source context

[Research dossier](Dumroo-research.md) · [Opportunity analysis, A1–A3](Opportunity-discovery.md) · [Domain terms](GLOSSARY.md). [US DOT practitioner discussion](https://www.its.dot.gov/resources/pcb/trainings/cs4ops/part-5/) describes camera and multiple-source verification. This motivates the scenario, not the invented decision policy. [Vouch](https://github.com/Vasu-Rocks/vouch-agent-network) and [GridPact](https://github.com/meet2tanishqpal-sudo/gridpact-dumroo-hackathon) describe reviewer testing and counterexamples. They do not establish demand or winning odds.
