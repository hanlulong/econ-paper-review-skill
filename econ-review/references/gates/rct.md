# Randomized and Survey Experiment Lens

Load this lens only when random assignment by researchers, a program, or a lottery identifies a headline claim. It covers field, laboratory, online, and survey experiments. Use the generic experimental branch first.

## Scope

Distinguish individual, group, paired, stratified, factorial, and several-arm assignment; full and partial take-up; and outcomes that are records, behavior, or survey answers. A natural experiment described as “as good as random” needs its own argument for assignment and is not covered here.

General advice on clustering, multiple tests, attrition, covariates, and randomization tests is in [inference-audit.md](../inference-audit.md). This lens adds only what depends on the experimental design.

## Required design facts

Record:

- how participants were recruited, and whether after their group was assigned, which can make arms differ despite full follow-up;
- the unit and level of assignment, how the draw was made, any pairs or strata, the assignment probabilities, and any re-randomization. Independent draws rarely give arms of exactly equal size, so equal arms suggest that the numbers were fixed in advance;
- what each arm received, including the comparison arm;
- how many were assigned, took up the treatment, and were observed at each follow-up, by arm;
- the estimand: effect of being assigned, effect on those who took it up, or a contrast between arms;
- the registration or analysis plan, if any, and its primary outcomes;
- contact between arms and, where the outcome is an answer, what respondents saw, when they answered, and who could see the answers, such as an employer.

Look in the appendix, the registry entry if the paper identifies it, and the survey instrument before calling a fact missing. If a material fact is still missing, classify the judgment `inconclusive_from_text`.

## Conditional checks

### RCT-01 — The effect reported matches assignment and take-up

**Trigger:** some people assigned to treatment did not receive it, or some controls did. The comparison by assignment is protected by randomization. An effect on those who took up the treatment also needs assignment to work only through take-up, and randomization does not supply that. If some controls were treated too, the estimate describes only people whom assignment moved, and it needs assignment to have discouraged no one. Comparisons by treatment received, or after dropping people who did not comply, need much stronger assumptions. Look for take-up by arm and a sentence that states the estimand. Repairs: lead with the effect of assignment, or state the exclusion assumption and the group it describes. If the instrumental-variables estimate is the headline, also use [iv.md](iv.md).

### RCT-02 — Uncertainty follows the level of assignment

**Trigger:** assignment by group, pair, or small stratum, or errors clustered at a level other than that of assignment. Choose the level with the clustering part of [inference-audit.md](../inference-audit.md). If individuals were assigned one by one, correlation within villages or classes is not by itself a reason to cluster there. It matters if the villages were themselves sampled and the claim is about others like them. Experiments add three cases.

- *Errors clustered below the assigned group.* Ask first for clustering on the group, even when households were sampled at the lower level or it gives many more clusters. Count the assigned groups.
- *Group trials with pairs or strata of fewer than about ten groups, analyzed at the individual level with pair or stratum effects.* With the usual formula, clustering on the group rejects too often; cluster on the pair or stratum. Group-level CR2 or jackknife errors that count those effects, or a wild cluster bootstrap, are usually sound; CR2 and the bootstrap can still fail if one group dominates its stratum, and with pairs the jackknife is much too wide, so question a null result that rests on it. In the source's simulations a 5 percent test rejects about 16 percent of the time with pairs, 9 with four groups per stratum, and 6 with ten, so this is a main point for pairs, a refinement for larger strata. With fewer than 20 pairs, clustering on the pair can be unreliable too; ask for a randomization test that repeats the actual assignment. Do not raise this for individually randomized pairs, where the usual robust errors with a degrees-of-freedom correction are adequate.
- *Laboratory subjects who interact or see each other's choices.* Ask how the paper allows for dependence within a session.

### RCT-03 — Attrition can break the comparison

**Trigger:** outcomes are missing for some of those assigned, and the missing share is large enough to change the headline. For a yes-or-no outcome, set that share beside the effect in percentage points. Compare baseline outcomes across arms among those observed and, separately, among those lost. If no baseline outcome exists, or it barely predicts the later one, use baseline characteristics that do. Equal attrition rates are neither necessary nor sufficient for a valid comparison. Ask whether the claim is about respondents or about everyone assigned, because the two need different conditions. If the paper reports Lee bounds, check how they were computed, within each cell if they use covariates. The observations removed must come from the arm with the higher response rate, and the share removed is the gap in response divided by that arm's rate. Trimming the other arm does not bound the effect. The bounds assume that assignment moved response in one direction only, and they describe people who would respond in either arm. Repairs: that comparison in one table, bounds whose assumptions fit, or a claim limited to respondents.

### RCT-04 — Treated shares that differ across strata

**Trigger:** treated shares that differ across strata by design. The raw difference in means then picks up differences between strata; look for stratum effects or weights. Two more points matter only if effects plausibly differ across strata. Stratum effects favor large, evenly split strata, so the result need not be the average for everyone assigned. With several arms, the coefficient on one arm can pick up part of another's effect. The source finds this in observational studies but in none of its six experiments. Repairs: compare each arm with control within strata and average by stratum size, interact arms with strata, or state the weighting.

### RCT-05 — Factorial designs

**Trigger:** two treatments are cross-randomized and the regression leaves out the interaction. The coefficient then averages over the other treatment, including any interaction. It is not the effect relative to a group that received nothing. Dropping the interaction because it was insignificant does not solve this. Look for all cell means or the full model, including in the appendix. Repairs: report them, or say in words that the effect averages over the other arm. Do not object when the paper planned and states the averaged effect.

### RCT-06 — Contact between arms

**Trigger:** treated and control units can meet, compete, or share resources, as workers in one factory do. First name the channel, who is exposed, and the direction of bias, or why it is unclear. Look for distance between units, group assignment, varying treatment shares, or a control group out of reach. Repairs: compare controls with more and less exposure, or describe the estimate as relative to an exposed control group.

### RCT-07 — Information and survey treatments

**Trigger:** the treatment is information or wording, or the outcome is an answer given soon after it. Check four things. First, the comparison: against a group that receives no information, beliefs change mostly for people who were wrong, but attention or reduced uncertainty can also matter; against a group that receives different information, effects come from the contrast between messages. Either can be right for the question asked. Second, whether a number shown in the treatment could anchor a numerical answer. Third, whether respondents could guess the purpose of a sensitive question, or expect an employer or sponsor to read the answer. Fourth, whether an encouragement, such as a reminder to save, can by itself change what people report, even when both arms get the same questions. Useful evidence is a delayed follow-up, a real-stakes or behavioral outcome, or a question unrelated to the number shown. Typical demand effects appear modest in standard experimental tasks, so name the reason to expect larger ones here.

### RCT-08 — Registration and what is reported

**Trigger:** the paper cites a registration or plan, or calls its analysis pre-specified. Compare the registered primary outcomes, sample, and arms with those reported. A disclosed and explained change is not a defect. Raise an unexplained one when it affects the headline. How much detail a plan needs, and how to correct for several tests, are debated: one recent model supports some correction, but less than is standard. Ask which family of outcomes supports the claim, not for one procedure. If the paper cites a registration without a name or number, ask for it in a minor comment. An anonymous manuscript may have to leave it out, so do not infer a departure from the plan.

### RCT-09 — Outcomes that exist only for a group the treatment can change

**Trigger:** a headline outcome is defined only for units that reach some status after assignment, such as profit among operating firms or wages among the employed, and the treatment may affect who reaches it. Randomization makes everyone assigned comparable, not those who reach the status, and full survey response does not help. Look for the effect on the status itself. If there is one, the gap in the conditional average mixes changes for units that would have had the status anyway with changes in who has it. No average effect is reassuring only if the treatment could not move some units in and others out. To see the scale, compare the share with the status times the conditional average in each arm. Repairs: the outcome for everyone assigned, or for those with the status at baseline, including any who later lose it, with zero where that is the true value (earnings, not an hourly wage); bounds as in RCT-03; or wording that describes a difference among those with the status.

## Do not overclaim

- Do not read a few significant baseline differences as failed randomization. Joint balance tests with robust errors reject too often when there are many covariates; a randomization-based p-value avoids this.
- Do not read equal arms, or silence about recruitment or the draw, as a failure of the design. Ask how it was done, in a minor comment unless a headline claim turns on it.
- Do not call missing registration a flaw by itself, and do not treat analyses outside a plan as misconduct. Label them exploratory.
- Do not ask for a new arm, a new follow-up, or a larger sample. Ask what the existing data can support.
- Do not ask for survey weights, a power calculation, or bounds unless a claim depends on them.
- Dismiss the concern if the appendix or registry already answers it.

## Verified canonical sources

All verified 2026-12-24 unless a later date is given. Where a working-paper version was read, the link leads to it.

- Susan Athey and Guido Imbens (2017), “The Econometrics of Randomized Experiments,” in *Handbook of Economic Field Experiments*. [arXiv version](https://arxiv.org/pdf/1607.00698). Supports RCT-01, RCT-04, and RCT-06.
- Clément de Chaisemartin and Jaime Ramirez-Cuellar (2024), “At What Level Should One Cluster Standard Errors in Paired and Small-Strata Experiments?” *American Economic Journal: Applied Economics*. [arXiv version](https://arxiv.org/pdf/1906.00288). Supports RCT-02, including the threshold of ten, which the authors call somewhat arbitrary, the rejection rates (Online Appendix Table E1), and the limit of about 20 pairs (Section III). The exceptions are separate calculations.
- Guillaume Fréchette (2012), “Session-Effects in the Laboratory,” *Experimental Economics* 15(3): 485–498. [Working paper](https://cirano.qc.ca/files/publications/2006s-21.pdf). Supports the note on laboratory sessions in RCT-02. Verified 2026-12-25.
- Dalia Ghanem, Sarojini Hirshleifer, and Karen Ortiz-Becerra (2026), “Testing Attrition Bias in Field Experiments,” *Journal of Human Resources* 61(2): 690–731. [Working paper](https://webarchive.ucr.edu/economics.ucr.edu/repec/ucr/wpaper/202218R.pdf). Supports RCT-03.
- Paul Goldsmith-Pinkham, Peter Hull, and Michal Kolesár (2024), “Contamination Bias in Linear Regressions,” *American Economic Review* 114(12): 4015–4051. [arXiv version](https://arxiv.org/pdf/2106.05024). Supports RCT-04.
- Karthik Muralidharan, Mauricio Romero, and Kaspar Wüthrich (2025), “Factorial Designs, Model Selection, and (Incorrect) Inference in Randomized Experiments,” *Review of Economics and Statistics* 107(3): 589–604. [Author version](https://econweb.ucsd.edu/~kamurali/papers/Working%20Papers/CrossCuts%20%28Current%20WP%29.pdf). Supports RCT-05.
- Ingar Haaland, Christopher Roth, and Johannes Wohlfart (2023), “Designing Information Provision Experiments,” *Journal of Economic Literature* 61(1): 3–40. [Working paper](https://warwick.ac.uk/fac/soc/economics/research/workingpapers/2020/twerp_1275_-_roth.pdf). Supports RCT-07.
- Jonathan de Quidt, Johannes Haushofer, and Christopher Roth (2018), “Measuring and Bounding Experimenter Demand,” *American Economic Review* 108(11): 3266–3302. [AEA record](https://www.aeaweb.org/articles?id=10.1257/aer.20171330). Supports the size of demand effects in RCT-07 (abstract read).
- Abhijit Banerjee and coauthors (2020), “In Praise of Moderation,” on pre-analysis plans. [Working paper](https://economics.mit.edu/sites/default/files/publications/InPraise.pdf). Supports RCT-08.
- Davide Viviano, Kaspar Wüthrich, and Paul Niehaus (2026), “A Model of Multiple Hypothesis Testing,” *Review of Economic Studies*. [Manuscript](https://www.restud.com/wp-content/uploads/2026/03/MS35022manuscript.pdf). Supports the debate noted in RCT-08.
- David S. Lee (2009), “Training, Wages, and Sample Selection: Estimating Sharp Bounds on Treatment Effects,” *Review of Economic Studies* 76(3): 1071–1102. [Author manuscript](https://www.princeton.edu/~davidlee/wp/resrevision8.pdf). Supports RCT-09 and the check of reported bounds in RCT-03. Verified 2026-12-25.
- Jacob Montgomery, Brendan Nyhan, and Michelle Torres (2018), “How Conditioning on Posttreatment Variables Can Ruin Your Experiment and What to Do about It,” *American Journal of Political Science* 62(3): 760–775. [Manuscript](https://sites.dartmouth.edu/nyhan/files/2021/03/post-treatment-bias.pdf). Supports RCT-09. Verified 2026-12-25.
- Jason Kerwin, Nada Rostom, and Olivier Sterck (2024), on joint balance tests, IZA Discussion Paper 17217. [Working paper](https://docs.iza.org/dp17217.pdf). Supports the balance-test limit.
