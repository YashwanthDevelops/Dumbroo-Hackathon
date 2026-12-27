# Dumroo Hackathon 2026 | Track selection research

27 December 2026 · In-event snapshot · Decision horizon of 24 hours · No project concepts

**Recommendation — Problem 3, Mini Clinical Data Platform.** The supplied files remove most acquisition risk and the rules make a large share of the score independently checkable. The strongest objection is crowding. Multiple public entries already describe privacy controls and reproducible counts. Problem 2 has the most room for originality, at a higher cost in integration and testing. Problem 1 becomes much more attractive with prior quantitative research experience.

## How the ranking works

**My judgment.** Assume a generalist comfortable with Python, SQL and APIs, starting without a specialist codebase or paid data. Score each dimension from 1 to 5. Opportunity measures unresolved work relevant to the brief. Differentiation measures how readily reviewers could distinguish meaningful differences from visible entries. Feasibility covers completion, reruns and live changes. Winning potential measures how convincingly a reviewer can award the published points, including under follow-up questioning. These are comparative ratings, not probabilities.

| Rank | Problem | Opportunity 20% | Differentiation 20% | Feasibility 30% | Winning potential 30% | /5 |
|---|---|---:|---:|---:|---:|---:|
| 1 | 3 · Clinical data | 4 | 3 | 5 | 5 | 4.4 |
| 2 | 2 · Agent network | 5 | 5 | 3 | 4 | 4.1 |
| 3 | 1 · Trading | 3 | 4 | 4 | 3 | 3.5 |

I give completion and demonstrable scoring evidence the most weight because of the deadline and live code change. The two are related, so treat small differences cautiously. With equal weights, clinical and agents tie at 4.25. If agent experience lifts feasibility from 3 to 4, they also tie under the base weights. For an experienced quant with trusted data, raising trading feasibility to 5 and rubric confidence to 5 gives 4.4. No adjustment assumes easier judging in a less visible track.

## Organizer, incentives and prior results

**Verified public statements.** [Dumroo.ai](https://dumroo.ai/) markets K–12 analytics, personalization and teacher workflow tools. Its [leadership page](https://dumroo.ai/about) names Alok Rai as founder and CEO and Savya Rai as president and CMO. The [event site](https://dumroo.ai/hackathon/#s6) describes a 24-hour online build, one chosen problem, a code freeze, review by email and ten direct internship opportunities. The supplied briefs specify **27 December at 7 pm to 28 December 2026 at 7 pm IST**. No named judging panel, co-organizer or per-track allocation was verified. Leadership titles do not establish judging roles.

A [Dumroo company announcement visible in LinkedIn activity](https://in.linkedin.com/in/mdazizul7) describes this as its **first annual hackathon**, mentions school data and hiring, and refers to offers for the top ten teams. The event page uses the more cautious word “opportunity.” I could not verify team-size rules, offers per member, pay, or a separate prize pool. The released briefs specify three different domains and contain no education-alignment points.

**Previous winners and projects.** I found no verifiable earlier edition of this series, published winner list, winning repositories or past score sheets. The inaugural wording explains the gap. The event page's ten ranks are prize slots. The current repositories below are works in progress. There is no historical evidence for a preferred domain, stack or presentation style.

**Inference about objectives, strongest evidence first.**

1. **Recruiting and verifying authorship are central.** The internship incentive, AI decision log and live modification together test whether a candidate can defend and maintain AI-assisted work.
2. **Engineering judgment carries more weight than breadth.** Every brief rewards explanation of omissions. The domain tests expose unreliable results through unseen dates, hostile agents or replacement files.
3. **Transferable skills are plausible.** Data quality, controlled access, reasoning and automation match Dumroo's public business. There is no evidence that Dumroo plans to commercialize any particular entry or secretly favors healthcare.

## What actually earns points

**Primary documents.** Each two-page brief defines scope on page 1 and scoring, submission and final-round rules on page 2. Clinical implementation requirements and agent attack details continue on page 2.

| Category | [1 · Trading](C:/Users/Yashwanth/.t3/userdata/attachments/fc5ba7f7-11b1-49f6-9ebd-1b63f6047b7e-ce9c38e0-4e52-44a9-a592-418611098186-pdf.pdf) | [2 · Agents](C:/Users/Yashwanth/.t3/userdata/attachments/fc5ba7f7-11b1-49f6-9ebd-1b63f6047b7e-c83aa2c9-e4d3-4db2-b868-5de1e150a0d6-pdf.pdf) | [3 · Clinical](C:/Users/Yashwanth/.t3/userdata/attachments/fc5ba7f7-11b1-49f6-9ebd-1b63f6047b7e-1a5d1cbe-0492-46ce-8642-eef2fc99662f-pdf.pdf) |
|---|---|---|---|
| 25 | Decision system, five factors and rationale | Teamwork and discovery | Correctness from import to query |
| 25 | Backtest quality | Trust, safety and three attacks | Privacy, safety and bad inputs |
| 20 | Code quality | Code quality | Code quality |
| 15 | Risk management | Original thinking | Original thinking |
| 15 | Demo, explanation and AI log | Demo, explanation and AI log | Demo, explanation and AI log |

**Common rules.** Working code, setup instructions, a short demo and a one-page design account including omissions and AI use. Detail AI errors and corrections or rejected suggestions. Agents must also document each attack outcome. Finalists have 15 minutes to explain and modify code. Clinical finalists also answer a new research question. Bonuses add **zero points** and may separate close entries. Trading's bonus concerns a self-devised factor, agents' an extra feature, clinical's consistent date shifting and an extra feature. Originality remains separately scored on 2 and 3.

**Interpretation.** Half the points relate directly to two domain tests. Code and communication together carry 35. There is no standalone score for interface polish, deployment, model size or extra features. Missing a trading profit target is expressly permissible with honest testing. The agent brief explicitly values disclosure of a failed defense. There is no published numerical penalty schedule for individual failures.

## Competition observed during the event

**Method.** A [GitHub repository search including README text](https://github.com/search?q=dumroo+hackathon+in%3Areadme+created%3A2026-12-27&type=repositories) returned 31 repositories in the observed snapshot. I classified the visible README introductions by stated problem or unmistakable task. A narrower [metadata search](https://github.com/search?q=dumroo+hackathon&type=repositories) found 12 and missed all three finance examples. These overlapping searches must not be added. Counts below refer only to the 31. Public code changes, search indexing lags, and private or differently named work is invisible. No code was executed or performance claims verified.

| Track | Public descriptions observed | Forecast and confidence |
|---|---|---|
| Clinical · 13 | [LUMEN](https://github.com/UroojAslamm/lumen-clinical-data-platform), [SQLite implementation](https://github.com/Bsh54/dumroo-clinical-platform), [quarantine-first pipeline](https://github.com/codebyraunak/dumroo-clinical-data-platform), [Sieve](https://github.com/Dhruv-9927/Sieve) | High confidence in repeated local databases, counts-only interfaces and cleaning reports. Success on the headline query alone will be common. |
| Agents · 12 | [GridPact](https://github.com/meet2tanishqpal-sudo/gridpact-dumroo-hackathon), [Vouch](https://github.com/Vasu-Rocks/vouch-agent-network), [AgentNet](https://github.com/hafiznaveedchuhan-ctrl/agentnet-trust), [AgentMesh](https://github.com/ShivaKumarS-code/AgentMesh) | High confidence in capability directories, signed identities, reputation based on checked work and scripted incident demonstrations. Several authors already emphasize verification. |
| Trading · 3 | [FactorLens](https://github.com/Das-R10/dumroo) describes a weighted US equity system. [NIFTY futures](https://github.com/Rishith1705/Five-factor-NIFTY-trading-system) reports a losing holdout. [NSE equities](https://github.com/vishxcodes/trading-decision-system) describes rules frozen before testing. | Moderate confidence in explainable rule-based backtests. A transparent negative result and a frozen test are already visible. Low confidence about total popularity. |
| Unclassified · 3 | [Setup only](https://github.com/yashkumarvaibhav/quorum-clinical), [placeholder](https://github.com/suzangyawali/dumroo-build-2026), [title only](https://github.com/gaganTakIITD/DUMROO-AI-HACKATHON) | Excluded from track assignments even when a repository name hints at a domain. |

**Limits.** These are author descriptions, not verified entries or distinct teams. The sample suggests a high baseline for all three problems. It cannot establish odds, completeness, actual registration shares or whether any track is undersubscribed.

## 1st · Problem 3 — Mini Clinical Data Platform

**Required outcome.** [Clinical brief, pp. 1–2](C:/Users/Yashwanth/.t3/userdata/attachments/fc5ba7f7-11b1-49f6-9ebd-1b63f6047b7e-1a5d1cbe-0492-46ce-8642-eef2fc99662f-pdf.pdf). One command must accept a folder containing four CSVs, with possible retesting on different patients. The cohort counts distinct people aged at least 18 at their earliest metformin start, with diabetes code 44054006 at any time and a 4548-4 result strictly above 5.7% on a strictly later calendar day. Dates are read as written. This is a competition definition, not medical guidance.

**Dataset verified directly.** I downloaded the [organizer's four-file archive](https://dumrooai-my.sharepoint.com/:u:/g/personal/azizul_dumroo_ai/IQCNlCU_IShTT6RMLz9yHqSAAeS2A_P9ysTUT9b8mRa91F0?e=d6IsPb) without credentials and scanned it in memory. The compressed file was 44,870,871 bytes. The [MITRE Coherent registry](https://registry.opendata.aws/synthea-coherent-data/) documents its broader synthetic source. The brief identifies CC BY 4.0 and limits use to this extract and derived test data. No real records, supplementary datasets or uploaded data. No external clinical API is necessary.

| File | Rows verified | Aggregate profiling result |
|---|---:|---|
| patients | 3,539 | 1,660 blank ZIP fields |
| conditions | 35,874 | 382 rows coded 44054006, 22,007 empty stop dates |
| medications | 371,210 | 28,065 descriptions containing metformin, all under 860975. 83,270 empty reason codes |
| observations | 1,480,409 | 31,234 rows coded 4548-4, all in %. 51,831 blank units and 69,531 empty encounters |

These are CSV record counts before deduplication, not patient counts. I counted empty strings, matched medication descriptions case-insensitively and grouped observations by code and literal unit. **Five codes have multiple unit strings.** For 10834-0, 12,773 rows say g/L and 10 say g/dL. Code 33914-3 includes both mL/min and a surface-area-indexed label. A different string does not by itself establish a safe conversion. A blanket rule discarding every incomplete row would remove many records without establishing invalidity.

**Existing solutions.** [OHDSI's Synthea ETL tutorial](https://github.com/OHDSI/Tutorial-ETL/blob/master/etl/etl-synthea/README.md) covers mapping into OMOP with DuckDB. [Data Quality Dashboard](https://ohdsi.github.io/DataQualityDashboard/) checks standardized data and [ATLAS/WebAPI](https://ohdsi.github.io/ROhdsiWebApi/articles/UsingROhdsiWebApi.html) supports cohort definitions. [DuckDB's reject tables](https://duckdb.org/docs/data/csv/reading_faulty_csv_files) capture parser errors. These are useful precedents. A full OMOP conversion is outside the stated requirements, and parser rejects cover only a subset of semantic errors.

**Unresolved work and overlooked scoring risks.**

- **Correctness beyond the answer.** A many-to-many join can inflate records. An exact 18th birthday, same-day timestamps, an earlier prescription before adulthood or an equality at 5.7 can change membership. The one observed medication code does not establish completeness on a replacement folder.
- **Auditability versus privacy.** Every removed or rejected row needs a reason, with counts by rule. Stable replacement identifiers must preserve joins. Raw parser errors, exports and logs can disclose identifiers even if the query API is clean. This is a direct conflict between two requirements when handled carelessly.
- **Aggregate disclosure.** The API must support counts by diagnosis, drug or lab value and refuse counts below 10. Two permitted overlapping counts can still reveal one person's inclusion. The brief requires a written treatment of this risk. [ONS disclosure guidance](https://www.ons.gov.uk/methodology/methodologytopicsandstatisticalconcepts/disclosurecontrol/policyonprotectingconfidentialityintablesofbirthanddeathstatistics) explains why suppression may require additional protection. The threshold is an event rule, not a general privacy guarantee.
- **Validation burden.** At least three self-created bad inputs must be demonstrated. Optional shifting must preserve results across all files. Equal day offsets preserve order but can alter calendar-age boundaries around leap years. The new live question makes narrow, hard-coded logic particularly risky.

**Verdict.** Highest confidence in an end-to-end demonstration. Differentiation is constrained by a common input and identical question. The broadest opportunity is evidence that the result survives changed inputs without disclosing records.

## 2nd · Problem 2 — Social Network for AI Agents

**Required outcome.** [Agent brief, pp. 1–2](C:/Users/Yashwanth/.t3/userdata/attachments/fc5ba7f7-11b1-49f6-9ebd-1b63f6047b7e-c83aa2c9-e4d3-4db2-b868-5de1e150a0d6-pdf.pdf). Three cooperating agents must complete one real task. Adversarial agents are additional. Profiles include owner, capability and permissions. Partner selection must be autonomous. People must see actions and reasons and be able to stop activity. Reputation must rise and fall. Judges must be able to rerun impersonation, fake reviews and bad work, with a record of each attempt, response and reputation consequence.

**Available technology and constraints.** Only test accounts and invented data are allowed. No real outreach, spending, public posting or submitted secrets. No required corpus, hosted model or named protocol. [A2A](https://a2a-protocol.org/latest/specification/agent-card/) covers capability descriptions, authentication requirements and task operations. [CrewAI](https://docs.crewai.com/edge/en/concepts/crews) provides collaborative execution and callbacks. [ERC-8004](https://eips.ethereum.org/EIPS/eip-8004) separates identity, reputation and validation registries. These are precedents for different parts of the brief. Their existence makes basic routing and score storage weak originality claims. An external registry is unnecessary for the event.

**Unresolved work and overlooked scoring risks.**

- **Identity and independent reputation are different claims.** Control of a credential does not prove that ten reviewers represent ten independent owners. [Douceur's Sybil analysis](https://www.microsoft.com/en-us/research/publication/the-sybil-attack/) explains the importance of identity assumptions. A local demonstration needs defensible limits on what it proves.
- **Quality is task-dependent.** A well-formed response can be substantively wrong. A reviewer may share the producer's errors. Reputation changes are only as persuasive as the evidence that work was judged correctly.
- **Control and discovery can be superficial.** A predetermined handoff can look autonomous in one run. A2A describes cancellation as an attempt that can fail. A visible stop control alone does not establish what happens to work already underway.
- **Repeatability.** Variable model responses, previous reputation state and dependency failures can change a rerun. The trust score and teamwork each carry 25 points, so failure in either can be costly even with a compelling demo.

**Verdict.** Highest originality ceiling. The additional 15 points for original thinking reward genuine design reasoning. The difficulty is convincing judges of several independent properties within one short demonstration. A team experienced in distributed workflows may reasonably rank this first.

## 3rd · Problem 1 — Five-Factor Trading Decision System

**Required outcome.** [Trading brief, pp. 1–2](C:/Users/Yashwanth/.t3/userdata/attachments/fc5ba7f7-11b1-49f6-9ebd-1b63f6047b7e-ce9c38e0-4e52-44a9-a592-418611098186-pdf.pdf). One product class and market, at least two years of daily data, five justified factors with evidence of their contribution, and explained buy, sell or abstain decisions. Entry, exit, sizing, a periodic profit target, per-trade and overall loss limits, costs and a genuinely unseen final period are required. Report profit by period, win rate, largest drawdown and target performance. Historical or simulated testing only. No real money.

**Existing solutions and access.**

| Source | What is available | Constraint |
|---|---|---|
| [NSE archives](https://www.nseindia.com/resources/historical-reports-capital-market-daily-monthly-archives) and [exchange data inventory](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Data%20list%20under%20NSE%20Data%20Sharing%20Policy%20for%20Research%20and%20Analysis_20250728.pdf) | Daily market files, price and volume history | Check instrument coverage, corporate actions and distribution terms. Archive availability alone does not ensure a clean continuous series. |
| [Dukascopy historical export](https://www.dukascopy.com/swiss/english/marketwatch/historical/) | Free forex CSV export across time frames | Verify date range, session boundary and quote side. |
| [Alpha Vantage daily API](https://www.alphavantage.co/documentation/#daily) | Equity OHLCV with an API key | The free compact daily response has 100 points. Full daily history is premium. One compact response cannot satisfy the brief. |
| [TA-Lib](https://ta-lib.org/), [Backtesting.py](https://kernc.github.io/backtesting.py/doc/examples/Quick%20Start%20User%20Guide.html), [QuantConnect](https://www.quantconnect.com/splash) | Standard indicators, single-instrument simulation, cost and execution modeling | Libraries cover mechanics. They do not establish independent factor value or honest validation. |

Market resources are documentation-verified options. I did not download a two-year market series or validate account entitlements.

**Unresolved work and overlooked scoring risks.**

- **Five inputs can repeat one signal.** Multiple correlated transformations can count the same information repeatedly. The brief asks whether each helped. A combined equity curve does not answer that question.
- **Time leakage and selection.** A closing price may only become known after the assumed fill. Repeatedly consulting the final interval makes it part of model selection. [Bailey et al.](https://www.davidhbailey.com/dhbpapers/backtest-pseudo.pdf) document how trying many configurations can produce deceptive historical performance.
- **Execution realism.** Daily bars alone may not reveal which of two price thresholds was reached first. Gaps, transaction costs and instrument-specific assumptions affect whether reported loss limits are credible. Two years of daily history may contain few independent trades.
- **Scoring asymmetry.** Risk receives 15 dedicated points. Returns have no separate category. The visible finance examples already discuss held-out periods, so simply reporting one is unlikely to distinguish an entry.

**Verdict.** A working simulation is quite feasible. Establishing credible incremental value and robust risk behavior in a short window is harder. Sparse public visibility is interesting but insufficient evidence of easier selection.

## Decision boundary

Clinical ranks first for predictable verification, agents for freedom to distinguish the work, and finance for the largest potential benefit from prior domain expertise. The most consequential unknowns are the entrant's existing skills, actual private submission mix and cross-track selection method. Neither the public sample nor the organizer's education mission justifies assuming a hidden scoring advantage.
