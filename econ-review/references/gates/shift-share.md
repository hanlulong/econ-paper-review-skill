# Shift-Share and Examiner Instruments Lens

Load this lens only when a headline claim rests on one of two designs. In the first, common shocks are combined with each unit's exposure shares, as an instrument or directly as the regressor. In the second, cases are assigned to judges, examiners, or other decision-makers who differ in leniency. Use [iv.md](iv.md) first for relevance, exclusion, and interpretation.

## Scope

A design with one common shock and different exposure to it, seen before and after, is a difference-in-differences comparison; use DID-06 in [did.md](did.md). With one shock per period over many periods, the shift route below can still apply.

Settle the design of each headline estimate first: SS checks for shift-share, EX checks for examiners, never both for one.

## Required design facts

For shift-share designs, record:

- the shocks, how many there are, where they come from, and how much weight the largest receive;
- the shares, the date they are measured, and whether they add up to one for every unit;
- whether the paper argues that the shocks or the shares are as good as random;
- controls, fixed effects, and how standard errors are computed.

For examiner designs, record:

- how cases reach decision-makers, and within which cells (court and month, office and year) the assignment is random;
- the number of decision-makers and of cases for each;
- how leniency enters estimation, and the estimator;
- what else the same person decides about the case.

If a material fact is missing from the data section and appendix, classify the judgment `inconclusive_from_text`.

## Conditional checks

### SS-01 — Which variation is meant to be as good as random

**Trigger:** any shift-share design. The design can be justified by the shocks or by the shares, and either is enough. Decide from the paper's own argument and tests which one it relies on, then use only that check below. Raise a finding when the evidence offered supports one route and the argument needs the other.

### SS-02 — Relying on the shocks

**Trigger:** the shocks are argued to be as good as random. The shares may then be related to other determinants of the outcome, but the usual methods rely on many shocks, with none dominant. With few, randomization inference can work if the assignment process is known. Look for the effective number of shocks (one over the sum of squared average weights, with weights scaled to sum to one), and for balance: shocks against earlier characteristics of the shocked industries or origins, and the instrument against earlier unit outcomes. If shocks persist or are related within groups, compute that number by industry or group, not by industry and period. If shares do not add up to one, look for the sum of shares as a control, measured at the same date as the shares and interacted with period effects in a panel. Without it, units with a larger sum get systematically different instrument values even when shocks are random, unless the expected shock is zero in every period. Balance among the shocked industries cannot rule this out. Shares should be measured before the shocks begin. If shocks average local changes in the same units, as national industry growth does, leaving out the unit removes only the mechanical link: where shares are related to local conditions, the averages usually are too. Ask why that is enough, or for shocks measured elsewhere or the share route. Repairs: these controls and balance checks, or a claim limited to the plausibly random shocks.

### SS-03 — Relying on the shares

**Trigger:** the shares are argued to be as good as random. With outcomes in changes, or unit fixed effects, this pools several difference-in-differences comparisons, so each influential share needs its own parallel-trends argument. With levels alone, each must be unrelated to other causes of the level, which is often harder to defend. The route is more believable when shares are tailored to this treatment than when the same shares, such as industry employment, could carry many other shocks. Look for the shares with the most weight (Rotemberg weights), and their balance and earlier trends. Repairs: that table, and estimates that combine the shares differently. Estimates that differ across shares may reflect different effects, not a failed design.

### SS-04 — Standard errors match the route

**Trigger:** any shift-share design. When the argument rests on the shocks, units with similar shares have related instruments, and often related errors, wherever they are. In a placebo exercise, 5 percent tests with robust errors rejected up to 55 percent of the time. Look for exposure-robust errors or an equivalent regression at the level of the shocks, also for the first stage. When shocks persist across periods, or related industries move together, ask whether those errors treat them as independent: a robust error with one observation per industry and period can be too small. Repairs: cluster the shocks by industry or origin across periods, or by a broader group such as three-digit industries. When the argument rests on the shares, ordinary robust or clustered errors are appropriate; do not ask for exposure-robust ones.

### EX-01 — Random assignment within the right cells

**Trigger:** any examiner design. Name the cells within which assignment is random and check that they are controlled for. Other case characteristics are not needed for validity. Look for balance within cells. With many examiners or controls, balance tests that regress characteristics on a hand-built leniency measure, or that test all examiner indicators jointly, can fail even when assignment is random, so a failure is not proof.

### EX-02 — Estimation with many examiners

**Trigger:** few cases per examiner, or many cell controls relative to the number of examiners. Two-stage least squares on examiner indicators then drifts toward ordinary least squares. A leave-one-out leniency rate combined with many cell controls can be biased the other way. UJIVE deals with both; IJIVE and FEJIV are also reasonable. Both biases are roughly proportional to the selection bias in ordinary least squares, and the second is much smaller when the controls are removed before the case is left out, as in IJIVE. Check both points before asking for another estimator. If assignment is in groups, leave out the group, not only the case. Repairs: one of these estimators beside the reported one. Do not reject the design because a conventional first-stage F is small.

### EX-03 — Examiners who are lenient to some and harsh to others

**Trigger:** the estimate is read as an average effect for marginal cases. It is enough that, for each case, more lenient examiners are on average more likely to grant the treatment. Agreement in the ranking of examiners for every case is needed only for marginal-treatment-effect curves. Raise this only with a concrete reason to expect specialization. A positive first stage in relevant subgroups is useful evidence. The best-known formal test takes exclusion and the stricter ranking condition together, so a rejection does not show that the weaker condition fails.

### EX-04 — Examiners who decide more than one thing

**Trigger:** the examiner can affect the outcome in another way, through a second decision (sentence length after conviction) or the handling of the case (how long the decision takes). Ask whether leniency on the focal decision is related to the other channel; for time, regress processing time on the treatment with the same instrument and controls. If the paper itself reports such a relation, raise it and ask whether the decision alone explains it: a conviction that itself lengthens the case violates nothing. Sign the bias only if the channel's own effect on the outcome is clear. Repairs: show no such relation, treat the other channel as a second treatment (which needs strong assumptions), or describe the effect as that of drawing a more lenient examiner.

### EX-05 — Clustering in examiner designs

**Trigger:** the headline's precision depends on the level of clustering. Current guidance treats case assignment as the source of chance and clusters at its level, such as a shift or a day, not on the examiner. If each case had its own random draw within an office and month, no clustering is needed: those cells are controls, not clusters. With a fixed rotation, ask whether the order of cases could line up with it. A coarser level needs a reason, such as doubt that draws were independent, or effects that differ by office when the offices were drawn to stand for others. Many papers cluster on the examiner, and theory with many examiners is incomplete, so offer this as a suggestion, not as an error.

## Do not overclaim

- Do not require both shift-share routes, and do not call a design invalid because one of them fails.
- Do not ask for Rotemberg weights under the shift route.
- Do not demand every jackknife estimator, a monotonicity test, or a marginal-treatment-effect curve.
- Do not infer a violation from leniency that varies across case types.
- Dismiss the concern if the appendix already states the route or the cells and reports the matching evidence.

## Verified canonical sources

All verified 2026-12-24 or 25; each link leads to the version read.

- Kirill Borusyak, Peter Hull, and Xavier Jaravel (2025), “A Practical Guide to Shift-Share Instruments,” *Journal of Economic Perspectives* 39(1): 181–204. [Working paper](https://www.cemmap.ac.uk/wp-content/uploads/2024/12/CWP2224-A-practical-guide-to-shift-share-instruments-1.pdf). Supports the scope note and SS-01 to SS-04.
- Kirill Borusyak, Peter Hull, and Xavier Jaravel (2022), “Quasi-Experimental Shift-Share Research Designs,” *Review of Economic Studies* 89(1): 181–213. [arXiv version](https://arxiv.org/pdf/1806.01221). Supports the shift route and incomplete shares. Their [2025 review](https://researchonline.lse.ac.uk/id/eprint/123848/) covers few shocks.
- Rodrigo Adão, Michal Kolesár, and Eduardo Morales (2019), “Shift-Share Designs: Theory and Inference,” *Quarterly Journal of Economics* 134(4): 1949–2010. [arXiv version](https://arxiv.org/pdf/1806.07928). Supports the over-rejection figure and exposure-robust errors.
- Paul Goldsmith-Pinkham, Isaac Sorkin, and Henry Swift (2020), “Bartik Instruments: What, When, Why, and How,” *American Economic Review* 110(8): 2586–2624. [2019 version](https://paulgp.github.io/papers/bartik_gpss.pdf). Supports the share route.
- Paul Goldsmith-Pinkham, Peter Hull, and Michal Kolesár (2026), “Leniency Designs: An Operator's Manual,” *Journal of Economic Perspectives* 40(3): 213–240. [arXiv version](https://arxiv.org/pdf/2511.03572). Supports EX-01 to EX-05.
- Eric Chyn, Brigham Frandsen, and Emily Leslie (2025), “Examiner and Judge Designs in Economics: A Practitioner's Guide,” *Journal of Economic Literature* 63(2): 401–439. [Working paper](https://docs.iza.org/dp17636.pdf). Supports EX-03 to EX-05.
- Brigham Frandsen, Lars Lefgren, and Emily Leslie (2023), “Judging Judge Fixed Effects,” *American Economic Review* 113(1): 253–277. [AEA record](https://www.aeaweb.org/articles?id=10.1257/aer.20201860). Supports the joint test in EX-03 (abstract read).
