# Where users lose confidence in a decision

Dumroo · Discovery memo · 27 December 2026

**First discovery priority — C1, clinical cohort membership.** An analyst can give a consistent, plausible answer while applying the age rule to the wrong prescription. The investigator may never see the difference. **A1, acceptance of faulty agent work,** has the strongest broad practitioner evidence. **C2, laboratory comparability,** is the clearest issue directly observable in the supplied files. These three warrant the closest attention.

## Scope and evidence rules

I treated all three ranked briefs in the [research dossier](Dumroo-research.md) as in scope. The dossier supplies the event rules, competitor snapshot and aggregate file profile. The trees use one proposed outcome per track. Each leaf links to a numbered opportunity below. The [glossary](GLOSSARY.md) distinguishes terms that affect who makes a decision.

- **Observed** means a linked report, study, document or file observation. An issue is evidence of an incident, even if the product has since changed. A review establishes a person's experience. Neither establishes prevalence.
- **Inferred** covers the role maps, combined workflow sequences, opportunity wording, downstream consequences unless explicitly reported, and all scores. No first-hand interviews were conducted for this memo. A payer is a plausible budget holder, with no claim of purchasing intent.
- **Proposed measures** describe what improvement would mean. Baselines and meaningful target sizes remain unknown. No numeric satisfaction estimates were collected, so the ranking uses the requested eight dimensions instead of inventing survey data.
- **Premise checks.** A difficult judging requirement does not establish widespread demand. Required safety checks can be valuable even when slow. A high failure count matters less if the user can recover cheaply. The status quo in each case is the documented workaround or the explicitly labeled hypothesis.

## Opportunity ranking

Scores run from 1 to 5, equally weighted, maximum 40. Ties indicate similar priority. Severity ranges from inconvenience to a materially wrong or unsafe decision. Frequency ranges from exceptional to routine within the relevant workflow. Reach estimates how many people in that workflow face the exposure, from specialists to most participants. **Frequency and reach are low-confidence comparative judgments. No population totals are available.** Evidence ranges from speculation to independent corroboration. Gap means existing approaches leave substantial work. Measure means independent assessment is practical. Fit refers to explicit rubric coverage. Distinction means the pain exposes a meaningful difference beyond common entries in the dossier.

| Opportunity | Severity | Frequency | Reach | Evidence | Gap | Measure | Fit | Distinction | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C1 · Wrong cohort boundary | 5 | 4 | 4 | 5 | 4 | 5 | 5 | 5 | 37 |
| A1 · Wrong work accepted | 5 | 4 | 5 | 5 | 4 | 4 | 5 | 4 | 36 |
| C2 · Incomparable lab values | 5 | 4 | 4 | 5 | 4 | 5 | 5 | 4 | 36 |
| T1 · Ambiguous simulated exits | 5 | 3 | 3 | 5 | 4 | 5 | 5 | 5 | 35 |
| C3 · Unsafe combinations of counts | 5 | 3 | 3 | 4 | 4 | 5 | 5 | 5 | 34 |
| A2 · Failed or duplicated delegation | 4 | 4 | 4 | 5 | 3 | 5 | 5 | 3 | 33 |
| A3 · Dependent reviewers | 5 | 2 | 2 | 3 | 5 | 5 | 5 | 5 | 32 |
| T2 · Unexplained backtest drift | 4 | 3 | 4 | 5 | 3 | 4 | 4 | 4 | 31 |

The one-point lead is fragile. A one-step reduction in C1 frequency creates a three-way tie. A3 scores highly on technical relevance but its real-user reach is especially uncertain. T1 is trading's strongest opportunity even though trading ranked third for overall hackathon feasibility. A high opportunity score does not predict winning.

## Problem 3 · Clinical research

### People and decisions

| Role | Who and what is at stake |
|---|---|
| User and decision-maker | An investigator or feasibility lead decides whether a population merits further study. A study statistician interprets the count. |
| Operators | A data analyst translates eligibility rules. Data stewards reconcile source records. Clinical reviewers adjudicate ambiguous cases. Disclosure reviewers decide what can leave a protected environment. |
| Buyer | A research institution, health system or funded study may cover analyst time, data access and review. Which budget bears repeat work is unknown. |
| Beneficiaries and indirect effects | Research teams depend on valid denominators. People represented in real records bear disclosure risk and can be excluded by missing data. Dumroo uses synthetic records only. |
| Potentially underserved | Small research groups without dedicated informatics staff, and groups whose data are sparse enough to trigger suppression. Accessibility here concerns specialist knowledge and access to safe evidence. Disability-specific barriers were not established. |

### Current workflow reconstructed

1. An investigator states the population in clinical language. An analyst translates “first,” “after” and “adult” into dates and events. Hidden disagreements start here.
2. A steward reconciles local drug descriptions, patient links, units, blanks and repeated rows. Missing information can mean unknown, irrelevant or absent. Manual interpretation consumes specialist time.
3. The analyst selects the first event, checks age and applies diagnosis and laboratory rules. A misplaced filter can change who enters the cohort without an obvious error.
4. Clinicians or trained staff compare selected records against a reference judgment. [An eMERGE study](https://pmc.ncbi.nlm.nih.gov/articles/PMC9898520/) reports development and validation taking at least six months versus weeks for subsequent implementation in its NLP phenotype setting. This is context, not a timing estimate for Dumroo.
5. The analyst prepares aggregate results. In [OpenSAFELY's release process](https://docs.opensafely.org/outputs/output-checking/), two checkers independently review outputs and can return them for clarification. Missing context creates avoidable repeat reviews. There is no evidence the independent approvals themselves are unnecessary.
6. The investigator decides whether to pursue the study and may change a criterion. New results can conflict with previous counts or expose information in combination. Pressure for rapid feasibility numbers may compete with review quality.

### Opportunity tree

- **Outcome — Increase the share of all reviewed requests receiving a correct, disclosure-safe disposition on first review**, including justified refusals.
  - Investigator and cohort analyst → agreement on eligibility
    - **C1** → an earlier event disappears when age is filtered first → [ATLAS user confusion](https://forums.ohdsi.org/t/index-date-from-the-cohort-definition-function/10740) → how often does interpretation alter a study decision?
  - Laboratory data steward → comparable measurements
    - **C2** → one code spans different units → [OHDSI practitioner discussion](https://forums.ohdsi.org/t/harmonizing-measurement-numeric-values-and-units/21234) and supplied files → which differences are clinically comparable?
  - Researcher and disclosure reviewer → usable aggregate evidence
    - **C3** → separate releases reveal a protected subgroup → [OpenSAFELY example](https://docs.opensafely.org/outputs/sdc/) → which previous releases can the reviewer actually see?

### C1 · The earliest qualifying event can be the wrong event

**User, situation and behavior.** A cohort analyst translates an investigator's eligibility criteria into event order. An [ATLAS user](https://forums.ohdsi.org/t/index-date-from-the-cohort-definition-function/10740) asked “would the index date be the date of HBP, or would it be the date of Flu” when a second condition controlled inclusion. The response distinguishes the event date from later eligibility checks.

**Workaround and consequence.** Users seek expert clarification. [eMERGE](https://pmc.ncbi.nlm.nih.gov/articles/PMC9898520/) documents trained record review for validation. Without agreement, the wrong people may be counted even after deduplication. A study lead could commit resources on a misleading feasibility estimate.

**Gap and overlooked insight.** A cohort tool can faithfully execute a mistaken interpretation. Consider someone prescribed metformin at 17 and again at 19. Restricting prescriptions to adults first would wrongly admit that person. Diagnosis can occur at any time under this brief. A test later on the same day still fails. Equal totals can conceal offsetting membership errors.

**Outcome.** Reduce the fraction of independently adjudicated synthetic cases with incorrect membership, reporting false inclusions and exclusions separately. **Confidence high** in the mechanism, moderate in frequency. **Unknown** whether date interpretation or source incompleteness causes more real disagreements.

### C2 · A shared lab code can hide incompatible values

**User, situation and behavior.** A data steward pools lab results from multiple sources. [OHDSI practitioners](https://forums.ohdsi.org/t/harmonizing-measurement-numeric-values-and-units/21234) compare local units and debate mapping errors versus scale differences. The [dossier's file scan](Dumroo-research.md) found five codes with multiple unit strings. Code 10834-0 has 12,773 g/L rows and 10 g/dL rows.

**Workaround and consequence.** Practitioners discuss reconciling interchangeable units during data preparation and investigating exceptional mappings individually. A wrong scale can change threshold membership. Excluding every uncommon unit may systematically omit a source.

**Gap and overlooked insight.** A familiar code alone cannot establish comparable quantities. A filtration rate indexed to body surface area and an unindexed label deserve separate scrutiny. All 31,234 target HbA1c rows in this extract use percent. The headline query therefore supplies little evidence about broader unit handling. The 51,831 blank observation units are not automatically errors.

**Outcome.** Lower incorrect comparisons per adjudicated mixed-unit record while tracking valid results unnecessarily excluded. **Confidence high** in the observed inconsistency. **Unknown** which labels reflect metadata mistakes and whether other sites have comparable distributions.

### C3 · Two permitted counts can expose one person's contribution

**User, situation and behavior.** A disclosure reviewer assesses overlapping outputs while the researcher revises subgroups. [OpenSAFELY](https://docs.opensafely.org/outputs/sdc/) illustrates a hidden cell recoverable from totals. Its [review guidance](https://docs.opensafely.org/outputs/output-checking/) attributes roughly 10% of rejected outputs to missing underlying data. That percentage concerns rejected outputs only and does not measure privacy breaches.

**Workaround and consequence.** Researchers [group related requests](https://docs.opensafely.org/outputs/requesting-file-release/), apply suppression or rounding, and respond to reviewer questions. Repeat reviews delay access. Releasing related exact totals may disclose a sensitive attribute when subgroup membership is already known.

**Gap and overlooked insight.** Two nested groups with counts 21 and 20 pass the event's individual threshold. Their difference reveals a contribution of one. Identifying a person requires further knowledge. The decision depends on prior releases and the recipient's knowledge. Excessive refusal also impairs small-group research.

**Outcome.** Reduce unsafe approvals across adjudicated query histories, paired with the fraction of safe requests unnecessarily refused. **Confidence high** in the disclosure mechanism, moderate in workflow burden. **Unknown** how often overlapping requests cross reviewer or organizational boundaries.

**Changed conditions.** [OHDSI documents local conversion of Synthea data](https://github.com/OHDSI/Tutorial-ETL/blob/master/etl/etl-synthea/README.md). The supplied synthetic extract makes realistic-volume data errors observable without real records. It cannot establish patient harm or production release delays.

## Problem 2 · Agent collaboration

### People and decisions

| Role | Who and what is at stake |
|---|---|
| User | A research or operations lead delegates a bounded task and decides whether to rely on the result. An agent can select a partner, but the human owns the consequences. |
| Operators | Workflow engineers inspect failures. Domain reviewers check substance. Registry operators and agent owners resolve identity and reputation disputes where multiple owners participate. |
| Buyer and decision-maker | An operations or engineering budget may pay for model use, orchestration and reviewer time. A service owner decides what autonomy is acceptable. Security staff may restrict permissible actions. |
| Beneficiaries and indirect effects | Downstream staff reuse outputs. People affected by a wrong decision bear errors. Honest providers can lose work when review signals are unreliable. |
| Potentially underserved | Nontechnical supervisors who cannot interpret traces and newcomers without prior reviews. Whether they actually rely on open discovery is uncertain. |

### Current workflow reconstructed

1. A task owner specifies a goal, permissions and boundaries. The coordinator interprets what counts as complete. Missing criteria become expensive later.
2. A coordinator assigns or discovers workers from capability descriptions. Some teams operate entirely within trusted rosters. Independent reputation may be irrelevant there.
3. Workers receive context, act and hand results back. Missing context can cause refusal, repeated work or gaps. Retries consume time and model usage.
4. A supervisor checks progress and may interrupt it. [A2A](https://a2a-protocol.org/latest/specification/agent-card/) describes cancellation as an attempt that can fail. A stop request and confirmed cessation are separate events.
5. A reviewer checks substance before relying on the result. Checking every detail can consume much of the saved labor. Approving every intermediate handoff may be redundant in some tasks, but evidence does not establish which approvals can safely disappear.
6. Work may affect future selection. The incentive to be selected can reward friendly reviews. A coordinator's faulty instruction can also damage the reputation of an otherwise competent worker.

### Opportunity tree

- **Outcome — Increase the proportion of delegated tasks independently judged correct and within permission boundaries on the first attempt.**
  - Task owner → dependable acceptance decisions
    - **A1** → a finished task contains a substantive error → [production interviews](https://arxiv.org/abs/2512.04123) → how much work is repeated before acceptance?
  - Workflow operator → accountable division of labor
    - **A2** → a handoff drops context or repeats another worker's effort → [engineering case study](https://www.anthropic.com/research/multi-agent-research-system) → who is blamed for a failed handoff?
  - Cross-owner coordinator → credible prior performance
    - **A3** → different reviewers may be controlled by one party → [registry study](https://arxiv.org/abs/2606.26028) → do actual users choose strangers by reputation?

### A1 · A completed task still needs a second performance of the work

**User, situation and behavior.** An operations lead receives a convincing final result assembled by several agents. [Measuring Agents in Production](https://arxiv.org/abs/2512.04123) surveyed 306 practitioners and conducted 20 interview case studies across 26 domains. It reports 74% relying primarily on human evaluation and identifies reliability as the leading challenge. This covers production agents broadly. It does not show that 74% of individual outputs require rework.

**Workaround and consequence.** Human evaluation is documented. Repeating the original task to establish correctness is a plausible extreme whose frequency remains unknown. A premature acceptance propagates errors and may increase the worker's reputation. Excessive review consumes the time delegation was intended to save.

**Gap and overlooked insight.** [MAST](https://arxiv.org/abs/2503.13657) identifies verification and termination failures separately from inter-agent misalignment. A worker can return a well-formed result and still fail the user's substantive requirement. The most expensive error may occur when a reviewer confidently approves it.

**Outcome.** Reduce incorrect results accepted per independently adjudicated incorrect result, alongside reviewer minutes and erroneous rejection of good work. **Confidence high** in verification pain, moderate in duplicate labor. **Unknown** which tasks have independent ground truth and how often reviewers share the original mistake.

### A2 · The wrong party can bear the cost of a broken handoff

**User, situation and behavior.** A workflow operator investigates why three apparently capable agents failed to divide work. [Anthropic's engineering retrospective](https://www.anthropic.com/research/multi-agent-research-system) reports “subagents misinterpreted the task or performed the exact same searches as other agents.” A [CrewAI issue](https://github.com/crewAIInc/crewAI/issues/2606) separately documents a delegation validation failure before the worker could act.

**Workaround and consequence.** Anthropic describes revising task instructions and examining runs. The issue discussion debates prompting and validation. Operators spend time reconstructing handoffs, while repeated searches consume resources and omitted work goes unnoticed.

**Gap and overlooked insight.** Knowing who was selected does not reveal what that worker actually received. A rejected assignment, duplicated effort and bad execution imply different responsibility. Penalizing the selected worker for all three can degrade future partner choice.

**Outcome.** Reduce assignments requiring manual reallocation or repeated work because of a handoff error, and measure erroneous attribution to workers. **Confidence high** for handoff failures, low for reputational consequences. **Unknown** how much overlap is intentional independent checking.

### A3 · A coordinator cannot tell whether praise came from independent customers

**User, situation and behavior.** An operator selecting an unfamiliar third-party agent may rely on public ratings. An [empirical ERC-8004 preprint](https://arxiv.org/abs/2606.26028) reports weak links between reviews and verifiable interactions and flags coordinated reviewer behavior across three chains. Those classifications do not prove common ownership in every case.

**Workaround and consequence.** [ERC-8004](https://eips.ethereum.org/EIPS/eip-8004) discusses filtering feedback by trusted reviewers. Restricting choice to known parties is plausible, with no verified adoption rate. That can disadvantage capable newcomers. Accepting dependent endorsements may steer work toward poor providers.

**Gap and overlooked insight.** Distinct accounts provide weak evidence of independent judgment. Proving the identity of a service and establishing independence of its reviewers answer different questions. A bad reputation score need not mean bad work if feedback itself is unreliable.

**Outcome.** Reduce the share of partner choices reversed solely by dependent endorsements while tracking exclusion of qualified newcomers. **Confidence moderate** for public registries, low for ordinary workplaces. **Unknown** whether strangers transact often enough for the pain to dominate. If partners share one trusted owner, this branch falls sharply in priority.

**Changed conditions.** [LangChain's industry survey](https://www.langchain.com/2026-state-of-agent-engineering) reports 62% with detailed traces. The vendor's sample is not the entire industry. More inspectable activity makes responsibility easier to investigate, while correctness and reviewer independence still require separate evidence.

## Problem 1 · Historical trading research

### People and decisions

| Role | Who and what is at stake |
|---|---|
| User and operator | A systematic trader or junior quant prepares data, interprets trades and compares five-factor rules. An independent researcher may do all of this alone. |
| Decision-maker | A research lead or risk reviewer decides whether the evidence justifies more evaluation. An individual trader makes that call personally. |
| Buyer | An individual subscriber or research desk pays for data, charting, compute or analyst time. [TradingView reviews on G2](https://www.g2.com/products/tradingview/pricing) describe workflow convenience and price concerns. |
| Beneficiaries and indirect effects | Reviewers benefit from credible comparisons. Outside the event, portfolio stakeholders may bear the consequences of misplaced confidence. No actual trading is involved here. |
| Potentially underserved | Researchers with only daily history, restricted subscription tiers or no time to investigate data revisions. The size of this group is unknown. |

### Current workflow reconstructed

1. Select a product, history, factors and target. Record what information would have been known on each date. Cheap repeated testing creates an incentive to retain flattering configurations.
2. Obtain prices and reconcile sessions, adjustments and missing periods. Account tiers constrain access. A [free compact daily response](https://www.alphavantage.co/documentation/#daily) contains only 100 observations.
3. Simulate decisions, position sizes, costs and exits. Daily extrema establish a range but often leave order of events unknown.
4. Inspect anomalous trades manually. Reconcile disagreements with software behavior, documentation or support. Specialist execution knowledge can become the real access barrier.
5. Compare variants and evaluate the unseen period. [QuantConnect's research guide](https://www.quantconnect.com/docs/v2/cloud-platform/backtesting/research-guide) warns about repeated selection. Viewing the holdout and revising rules changes its evidentiary status.
6. Explain drawdown, targets and decisions to a reviewer. A later rerun may change results. Reapproval may be wasted if it simply repeats an unexplained comparison. No evidence establishes a universal approval process.

### Opportunity tree

- **Outcome — Increase the share of reviewed strategy comparisons whose conclusion remains valid under independent replay of the stated data and execution assumptions.**
  - Daily-data researcher → credible risk interpretation
    - **T1** → one bar supports conflicting exit sequences → [user incident](https://github.com/kernc/backtesting.py/discussions/989) → how many conclusions depend on ambiguous trades?
  - Research lead → fair comparison of strategy revisions
    - **T2** → the historical baseline changes without an intentional rule change → [researcher report](https://www.quantconnect.com/forum/discussion/12427/follow-up-question-regarding-quot-different-backtest-results-for-same-algorithm-quot/p1) → how often does drift reverse the decision?

### T1 · A reported win can depend on an unknowable sequence

**User, situation and behavior.** A daily-data researcher reviews a trade whose entry and protective exit could both occur inside a single bar. A [Backtesting.py user](https://github.com/kernc/backtesting.py/discussions/989) reported “the following trade registers as a win instead of a loss” and described unsuccessful attempts to modify a local copy. This is a user report. The underlying order of prices was not independently established.

**Workaround and consequence.** Users examine individual candles and seek finer data. [TradingView demonstrates](https://www.tradingview.com/blog/en/accurate-backtesting-with-bar-magnifier-31746/) an example in which lower-timeframe history changes the inferred exit. A profitable-looking trade can change classification, affecting both drawdown and confidence in a loss limit.

**Gap and overlooked insight.** More granular data can resolve some cases, yet any remaining interval can still contain competing events. With a daily high above the target and a low below the stop after an open entry, either order may fit the same observations. A consistent simulated fill is still an assumption.

**Outcome.** Reduce the share of risk-limit verdicts asserted as definite when plausible within-bar sequences disagree. Track how often the overall conclusion changes. **Confidence high** in the mechanism, moderate in reach. **Unknown** whether the chosen strategy permits competing intraday events. If it only acts at the next open without intraday exits, priority drops.

### T2 · A researcher cannot attribute a changed result to a changed rule

**User, situation and behavior.** A researcher reopens an earlier comparison to judge a factor revision. A [QuantConnect user](https://www.quantconnect.com/forum/discussion/15127/same-code-different-results/) reported “I reran the same test with identical code but I got different results.” A [second discussion](https://www.quantconnect.com/forum/discussion/12427/follow-up-question-regarding-quot-different-backtest-results-for-same-algorithm-quot/p1) explicitly connects dividend adjustments to difficulty comparing strategy revisions.

**Workaround and consequence.** Users supply engine versions, compare old runs and seek support. Another [user simplified the algorithm](https://www.quantconnect.com/forum/discussion/20205/different-results-for-the-same-backtesting/) to isolate differences. Hours spent investigating are plausible but unmeasured. A factor may receive credit for a data change, or a valid revision may be discarded.

**Gap and overlooked insight.** Adjusted history, data corrections and engine behavior are separate candidate explanations. A correction can improve accuracy and simultaneously impair comparability. Repeated investigation on previously unseen dates can undermine the final evaluation.

**Outcome.** Reduce the fraction of changed comparisons with unexplained attribution and the time to classify the change. **Confidence high** for reported incidents, moderate for general frequency. **Unknown** how frequently revisions alter the ranking of strategies rather than just terminal decimals.

**Changed conditions.** Lower-timeframe replay and hosted backtest comparisons are established capabilities. [TradingView user reviews](https://www.g2.com/products/tradingview/pricing) also describe the appeal of analysis and testing in one place. Convenience explains why people tolerate limitations. No recent breakthrough establishes the missing chronology of an old daily bar.

## What would change the ranking?

The most valuable missing evidence is a concrete recent decision, including the work performed before and after it. These are discovery questions, with no solution assumptions.

1. **Clinical analyst** — On the last eligibility disagreement, which record changed your interpretation, who resolved it, and did the study decision change? If almost all discrepancies were harmless, reduce C1 severity.
2. **Agent supervisor** — On the last result you rejected, what did you personally redo, what evidence changed your mind, and who bore the error? If verification takes seconds, reduce A1's burden estimate.
3. **Laboratory steward** — For the last unfamiliar unit, how many records were affected and how did you establish their meaning? If a validated source convention already resolves nearly all cases, reduce C2's gap.
4. **Trading researcher** — Which disputed fill or rerun last changed a decision to continue research? If none did, reduce the practical severity of T1 and T2.

No user counts, willingness to pay, breach rates, realized losses or time savings can be inferred from this evidence. These opportunities describe needs worth investigating. They do not establish product demand.
