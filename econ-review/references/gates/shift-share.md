# Shift-Share and Examiner Instruments Lens

Load this lens only when a headline claim rests on one of two designs. In the first, common shocks are combined with each unit's exposure shares, as an instrument or directly as the regressor. In the second, cases are assigned to judges, examiners, or other decision-makers who differ in leniency. Use [iv.md](iv.md) first for relevance, exclusion, and interpretation.

## Scope

A design with one common shock and different exposure to it, seen before and after, is a difference-in-differences comparison. Use DID-06 in [did.md](did.md) for it. When there is one shock per period over many periods, the shift route below can still apply through variation over time.

Settle which design each headline estimate uses before opening a check. The SS checks apply to shift-share estimates and the EX checks to examiner estimates. Do not apply both halves to one estimate. A paper that uses each design for a separate claim needs both halves, each for its own claim.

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

If a material fact is missing after checking the data section and appendix, classify the judgment `inconclusive_from_text`.

## Conditional checks

### SS-01 — Which variation is meant to be as good as random

**Trigger:** any shift-share design. The design can be justified by the shocks or by the shares, and either is enough. Decide from the paper's own argument and tests which one it relies on, then use only that check below. Raise a finding when the evidence offered supports one route and the argument needs the other.

### SS-02 — Relying on the shocks

**Trigger:** the shocks are argued to be as good as random. The shares may then be related to other determinants of the outcome, but there must be many shocks and none may dominate. Look for the effective number of shocks (one over the sum of squared average weights), and for balance: shocks against earlier characteristics of the shocked industries or origins, and the instrument against earlier unit outcomes. If shocks persist or are related within groups, compute that number by industry or by group, not by industry and period. If shares do not add up to one, look for the sum of shares as a control, measured at the same date as the shares and interacted with period effects in a panel. Without it, units with a larger sum get systematically different values of the instrument even when the shocks are random. Balance among the shocked industries cannot rule this out, because it does not compare units with larger and smaller sums. Shares should be measured before the shocks begin. Repairs: these controls and balance checks, or a claim limited to the shocks that are plausibly random.

### SS-03 — Relying on the shares

**Trigger:** the shares are argued to be as good as random. This works like several difference-in-differences comparisons pooled together, so each influential share needs its own parallel-trends argument. It is more believable when shares are tailored to this treatment than when the same shares, such as industry employment, could carry many other shocks. Look for the shares that receive the most weight (Rotemberg weights), and for balance and earlier trends for those shares. Repairs: that table, and estimates that combine the shares differently. Estimates that differ across shares may reflect different effects, not a failed design.

### SS-04 — Standard errors match the route

**Trigger:** inference in any shift-share design. When the argument rests on the shocks, units with similar shares have related errors wherever they are. In a placebo exercise, tests at the 5 percent level with robust errors rejected up to 55 percent of the time. Look for exposure-robust errors or an equivalent regression at the level of the shocks, and use the same approach for the first stage. Then ask whether those errors treat related shocks as independent. When the same industry or origin appears in several periods with persistent shocks, or related industries move together, a robust error with one observation per industry and period can be too small. Repairs: cluster the shocks by industry or origin across periods, or by a broader group such as three-digit industries, and recompute the first-stage F the same way. When the argument rests on the shares, ordinary robust or clustered errors are appropriate; do not ask for exposure-robust ones.

### EX-01 — Random assignment within the right cells

**Trigger:** any examiner design. Name the cells within which assignment is random and check that they are controlled for. Other case characteristics are not needed for validity. Look for balance within cells. With many examiners or controls, balance tests that regress characteristics on a hand-built leniency measure, or that test all examiner indicators jointly, can fail even when assignment is random. Do not treat such a failure as proof.

### EX-02 — Estimation with many examiners

**Trigger:** few cases per examiner, or many cell controls relative to the number of examiners. Two-stage least squares on examiner indicators then drifts toward ordinary least squares. A leave-one-out leniency rate combined with many cell controls can be biased the other way. UJIVE deals with both, and the source also treats IJIVE and FEJIV as reasonable. Both biases are roughly proportional to the selection bias in ordinary least squares, and the second is much smaller when the controls are removed before the case is left out, as in IJIVE. Check both points before asking for another estimator. If assignment is in groups, the group should be left out, not only the case. Repairs: one of these estimators beside the reported one. Do not reject the design because a conventional first-stage F is small.

### EX-03 — Examiners who are lenient to some and harsh to others

**Trigger:** the estimate is read as an average effect for marginal cases. It is enough that, for each case, more lenient examiners are on average more likely to grant the treatment. Agreement in the ranking of examiners for every case is needed only for marginal-treatment-effect curves. Raise this only with a concrete reason to expect specialization. A positive first stage in relevant subgroups is useful evidence. The best-known formal test takes exclusion and the stricter ranking condition together, so a rejection does not show that the weaker condition fails.

### EX-04 — Examiners who decide more than one thing

**Trigger:** the examiner can affect the outcome in another way, either through a second decision, such as conviction and sentence length, or through how the case is handled, such as how long the decision takes. Ask whether leniency on the focal decision is related to the other channel; for time, that means a regression of processing time on the treatment with the same instrument and controls. If the paper itself reports such a relation, raise the finding and say which way the bias is likely to run. Repairs: show that there is no relation, treat the other channel as a second treatment (which needs strong assumptions of its own), or describe the effect as that of drawing a more lenient examiner.

### EX-05 — Clustering in examiner designs

**Trigger:** the headline's precision depends on the level of clustering. Current guidance is to cluster at the level at which cases were assigned, such as a shift or a day, and not on the examiner. If each case was assigned separately, for example by rotation within an office and month, that means no clustering: the office-month cells are controls, not clusters. Many published papers cluster on the examiner, and the theory for designs with many examiners is still incomplete. Offer this as a suggestion, not as an error.

## Do not overclaim

- Do not require both shift-share routes, and do not call a design invalid because one of them fails.
- Do not ask for Rotemberg weights under the shift route.
- Do not demand every jackknife estimator, a monotonicity test, or a marginal-treatment-effect curve.
- Do not infer a violation from leniency that varies across case types.
- Dismiss the concern if the appendix already states the route or the cells and reports the matching evidence.

## Verified canonical sources

All verified 2026-12-24. Where a working-paper version was read, the link leads to it.

- Kirill Borusyak, Peter Hull, and Xavier Jaravel (2025), “A Practical Guide to Shift-Share Instruments,” *Journal of Economic Perspectives* 39(1): 181–204. [Working paper](https://www.cemmap.ac.uk/wp-content/uploads/2024/12/CWP2224-A-practical-guide-to-shift-share-instruments-1.pdf). Supports the scope note and SS-01 to SS-04.
- Kirill Borusyak, Peter Hull, and Xavier Jaravel (2022), “Quasi-Experimental Shift-Share Research Designs,” *Review of Economic Studies* 89(1): 181–213. [arXiv version](https://arxiv.org/pdf/1806.01221). Supports the shift route and incomplete shares.
- Rodrigo Adão, Michal Kolesár, and Eduardo Morales (2019), “Shift-Share Designs: Theory and Inference,” *Quarterly Journal of Economics* 134(4): 1949–2010. [arXiv version](https://arxiv.org/pdf/1806.07928). Supports the over-rejection figure and exposure-robust errors.
- Paul Goldsmith-Pinkham, Isaac Sorkin, and Henry Swift (2020), “Bartik Instruments: What, When, Why, and How,” *American Economic Review* 110(8): 2586–2624. [AEA record](https://www.aeaweb.org/articles?id=10.1257/aer.20181047). Supports the share route (abstract read; details from the 2025 guide).
- Paul Goldsmith-Pinkham, Peter Hull, and Michal Kolesár (2026), “Leniency Designs: An Operator's Manual,” *Journal of Economic Perspectives* 40(3): 213–240. [arXiv version](https://arxiv.org/pdf/2511.03572). Supports EX-01 to EX-05.
- Eric Chyn, Brigham Frandsen, and Emily Leslie (2025), “Examiner and Judge Designs in Economics: A Practitioner's Guide,” *Journal of Economic Literature* 63(2): 401–439. [Working paper](https://docs.iza.org/dp17636.pdf). Supports EX-03 to EX-05.
- Brigham Frandsen, Lars Lefgren, and Emily Leslie (2023), “Judging Judge Fixed Effects,” *American Economic Review* 113(1): 253–277. [AEA record](https://www.aeaweb.org/articles?id=10.1257/aer.20201860). Supports the joint test in EX-03 (abstract read).
