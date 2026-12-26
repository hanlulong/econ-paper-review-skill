# Detailed-Comment House Style

Use the issue-first, status-last presentation in both detailed-comment sections: substance findings in `report.md` and editing findings in `editing-comments.md`. Make the reasoning reader-centered and recognizably useful to an author rather than diagnosis-only feedback. Current author-facing capacities are 100 substantive and 30 editing comments; they never justify shortening, padding, merging unrelated issues, stopping discovery, or omitting a verified finding.

## Contents

- [Field order](#fixed-current-contract-field-order)
- [Reader-decision style and clarity register](#reader-decision-style)
- [Major and design-specific variants](#major-technical-comment)
- [Minor corrections](#minor-correction)
- [Tone, repair, and lint rules](#tone-and-title-rules)

## Fixed current-contract field order

Use these visible fields exactly once and in this order:

1. `Issue`: a one-sentence paper-specific diagnosis matching the ledger.
2. `Relevant text`: the shortest sufficient evidence. Render verbatim passages and normalized source transcriptions as block quotes. Render reviewer observations, figure/table observations, computations, comparisons, and checked absences as unquoted evidence notes. Do not expose internal bracket labels such as `[Reviewer observation]` in the report. Canonical `representation` metadata preserves provenance; never present reviewer prose or an omission as manuscript text. A verbatim quotation starts and ends at a sentence or clause boundary, or marks the omission with an ellipsis, and it keeps every word the concern depends on: the grammatical subject of an agreement error, the qualifier or adverb of an overclaim, the equation a specification comment is about. PDF text layers break sentences at typeset line ends, so continue the excerpt across the line break instead of stopping at it; the report rejoins those lines into running prose. If the paper is not in English, quote it in its own language and say in `Issue` or `Concern` what the quotation states.
3. `Concern`: explain, in complete sentences, the missing logical step and the paper-specific consequence. Say how far the evidence goes only where that changes what the author should do. Do not merely rename or repeat the issue.
4. `Suggestions`: give the minimum repair first, explain how it resolves the concern, and say what the proposed check would teach the reader if the broader claim is retained. Label optional strengthening as optional.
5. `Status`: `[Pending]`, always last.

The author never sees `findings.json`; the reports are generated from it. Write these fields knowing where each one appears:

| Printed as | Taken from |
|---|---|
| Heading | section, exhibit and page of the displayed evidence, then `title`. Name one section in `locator.section`, also for a comparison, and list the other places in `related_locations` |
| `Issue` | `issue` |
| `Relevant text` | `content` of the evidence row named in `display_evidence_id`, then the `content` of a checked-absence row, without quotation marks |
| `Concern` | `why_it_matters`, then `reader_effect`, then, in a critical or major comment, `evidence_boundary` where it states a limit the comment has not stated; a later sentence that repeats the issue or an earlier sentence is left out |
| `Suggestions` | `minimum_repair`, then the sentences of `fix.how` that add something new |
| Revision plan, "Action" | `minimum_repair`. Name the step that changes the result (solve again, re-estimate, replace the numbers), not only the check before it: the steps in `fix.how` stay in the comment |
| Revision plan, "Replace" and "Narrower claim" | `fix.patch`; `fix.claim_narrowing_alternative` |
| Revision plan, "Done when" | `fix.resolved_when` |
| Revision plan, "Payoff" | `fix.publishability`: one short sentence on what the repair achieves |

`Concern` is therefore up to three fields read as one passage. Put the argument in `why_it_matters`, and use the other two only for something it has not said: the effect on the reader or on another part of the paper, and a limit that changes what the author should do. `evidence_boundary` may not be empty, but the report leaves out a sentence that the comment already has. A minor or editing comment does not print the field, so put a limit that its author needs, such as that you read only an abstract, in `why_it_matters`. When no limit changes what to do, repeat there the sentence of `why_it_matters` that says what the evidence shows. A sentence written only to fill the field ends the comment on a concession.

These fields are printed too:

| Field | Where it is printed, and how to write it |
|---|---|
| `related_locations` | the plan, after the place in the heading |
| `fix.patch` | only the plan: `before` is the paper's present text and `after` the new one. Where a number is still open, leave a marked slot, such as `[estimate, 95 percent interval, all respondents]`, or give no patch. Write a formula in `after` as LaTeX between dollar signs. A comment that mentions "the suggested title" must give the title itself |
| `fix.claim_narrowing_alternative` | only the plan, and only where narrowing the claim is the repair and `fix.patch` is `null`: a narrower claim that the paper or the cited work supports, as a sentence for the paper; `null` when there is none or no claim is at stake |
| `fix.effort`, `fix.dependencies` | only the plan; a dependency appears as the comment it names |
| `rationale`, then `upgrade_condition` (`synthesis.json`) | the opening, for each principal concern: full sentences, the second an instruction that says what to do |
| `upgrade_conditions` (`synthesis.json`) | the list under "The assessment would improve with these revisions": each an instruction, such as "Report whether the gain remains when ...", and never a result that the author should obtain, such as "The gain remains when ..." |
| `claim_text`, `assessment_note`, `fair_restatement` (`external-sources.json`) | the literature section. `claim_text` is the claim itself in the paper's words, without a lead-in such as "The manuscript presents" |

The plan prints its fields without the comment, so each must be clear alone. Name the calculation, the range, or the studies it uses; do not write "the calculation above" or "these studies". After any late change of wording, read the field alone again and check what "this" and "in that case" now refer to. `repairability`, `fix.effort`, and `fix.requires_new_data` describe `minimum_repair`; a costlier repair that keeps the broader claim goes in `fix.how`, with what it needs.

A worked example, from `assets/examples/full/findings.json`:

> **Issue**: The proposition says that the action is unique for every parameter value, but at θ = c the two actions give the same payoff.
>
> **Concern**: Section 2 already shows that both actions maximize the payoff when θ = c. The proposition therefore contradicts the paper's own calculation at the one point where uniqueness is in doubt. A reader who relies on the stated result would conclude that the model always predicts a single action, although at the boundary it allows either one. *(`why_it_matters`)* The next sentence uses the proposition to summarize the comparative static, so the reader is not told what the agent does at the point where the choice switches from action 0 to action 1. *(`reader_effect`)* The argument for θ ≠ c needs no change, so only the statement of the result has to be corrected. *(`evidence_boundary`)*
>
> **Suggestions**: State that the action is unique when θ ≠ c and that both actions are optimal when θ = c. *(`minimum_repair`)* Make the same change in the sentence that summarizes the comparative static. If you prefer to keep a single prediction, name the rule that selects an action when the payoffs are equal and explain why it is reasonable in this setting. *(`fix.how`)*

Before finalizing, run `"$REVIEW_PYTHON" "$SKILL_ROOT/scripts/generate_reports.py" review/supporting` and read `report.md` once from start to end as the author would. Fix whatever is unclear, repeated, or abrupt in `findings.json`, never in `report.md`, and generate it again.

Keep `fix.what`, `fix.how`, and `fix.resolved_when` distinct, and do not copy the same recommendation into several fields. Name the other checked locations of a conflict in a compact sentence.

Leave a blank line after the block quote. This is a rendering requirement, not cosmetic: without it, CommonMark may absorb the following bold label into the quotation.

For a claimed contradiction, retain the exact operative words on both sides—especially direction, rounding language, qualifiers, domain, timing, units, and benchmark. Do not replace `rounded down` with `rounded`, or make an equivalent compression, when the omitted word changes the diagnosis. If exact wording defeats the contradiction, recast only the narrower concern that remains or delete the comment. When the prose and a table or figure disagree, name the record that decides, such as the code or the data behind the figure, and say what to change in each case. Say which of the two is wrong only when you have verified the other.

## Reader-decision style

Write each substantive comment to answer five questions:

1. What exact decision or interpretation does a reader need to make?
2. What does the evidence show, and what is missing?
3. Which paper-specific claim, estimate, proposition, counterfactual, or interpretation is affected?
4. What is the minimum sufficient repair, and what single decisive check is needed only if the broader claim remains?
5. What observable revision would close the comment?

Stop when the consequence is clear. Do not close with a contrast ("the evidence establishes X; it does not establish Y") or a concession ("the estimate itself is not affected"), and do not put another stock ending in its place. Add a limit only when it changes the consequence or the repair, and state it as a fact about this paper ("Table 5 pools both waves, so the check needs only a split of the existing sample"). Do not reassure the author about something you have not checked. Credit an existing safeguard only when it materially narrows the consequence or repair. Do not invent an author motive or hypothetical defense.

Make every comment self-contained. Do not assume the author has read the ledger, another comment, or an audit appendix. Walk through the reasoning in the order a reader encounters it: what the paper says, what follows from that evidence, which step does not follow, why that changes the interpretation, and how the proposed revision closes the gap. Scale the length to the severity and to the manuscript. Critical and major comments normally need three to six clear sentences in `Concern`, or two to three when the manuscript has only a few hundred words, and enough explanation in `Suggestions` to make the repair executable; a minor comment needs two or three sentences of `Concern`, about 40 to 60 words. These are guides, not word caps or a template to pad. When a recommendation calls for a diagnostic, explain what it tests and how the plausible outcomes would change the paper's claim. The author should never have to infer why a requested exercise matters.

Order comments by reader priority, not by where they happen to appear in the manuscript. Assign `importance_rank` by severity first (`critical`, `major`, `minor`, `info`), then decision role, the consequence for the paper, and the value of a feasible repair. Use manuscript position only to break a genuine tie. A critical finding is a verified issue that can invalidate or make uninterpretable a central claim and could plausibly drive rejection; classify it as potentially dispositive and reviewer P0. This is a substantive judgment, not a keyword, occurrence-count, or quota rule. Both Markdown reports and the viewer must preserve this ordering by default. The author's own P0/P1/P2 work choices remain separate.

Write like a thoughtful human referee speaking to an economist. Use natural transitions, varied cadence, and ordinary words where they preserve precision. Do not expose workflow language such as `canonical record`, `verification passed`, `coverage unit`, `finding ID`, `audit gate`, or `the checked manuscript` in author-facing prose. Avoid telegraphic noun strings, canned AI signposting, and identical sentence patterns across comments. A technically correct comment still fails the style check if the author must reverse-engineer the reasoning.

## Clarity register — non-specialist economist test

Write for a competent economist who does not work in the paper's method or setting. Preserve the technical content, but make the logic recoverable in one reading:

- Begin `Concern` with the observed gap or concrete consequence, not a bare test name, estimator name, acronym, or meta-instruction. Delete openings such as `The reader needs to`, `A reader should`, `This matters because`, or `The concern is`.
- Expand a non-obvious acronym introduced by the reviewer at its first use in each comment, then use the acronym consistently. If the quoted manuscript passage contains the acronym, gloss it in the author-facing prose before relying on it. Do not manufacture expansions for mathematical symbols, exhibit labels, standard units, or an acronym that appears only inside the verbatim quote.
- Give a short functional gloss for a load-bearing specialist term when an economist outside the subfield may not know what inference it controls. Explain what a named test or estimator checks before recommending it. Do not turn the comment into a glossary, and do not force a one-method-per-sentence rule when a comparison among methods is itself the issue.
- State the consequence in paper-specific terms: name the estimate, sign, proposition, counterfactual, exhibit, population, or interpretation that could change, or say what a reader could wrongly conclude. Avoid stopping at abstractions such as `threatens identification` or `changes the estimand`.
- State each repair once. Merge strategic direction and implementation into one sequence; do not concatenate two versions of the same recommendation. The report prints every sentence of `minimum_repair` and `fix.how` unless another sentence there already says all of it, so a paraphrase is printed twice. Preflight notes repair sentences that look alike. Explain why the change is sufficient and, when a diagnostic is requested, how each possible result would affect the claim.

The validator enforces only high-signal surface failures: prohibited meta-scaffolding at the start of `Concern` or `Suggestions`, malformed acronym capitalization, and a sentence within `Suggestions` that only restates another. Acronym and jargon adequacy remains a semantic verification pass because a universal hard-coded dictionary would misclassify field-standard vocabulary, manuscript-defined terms, symbols, and quoted text across empirical and theoretical papers.

## Major technical comment

The fixed fields provide scanability, not an excuse for compressed reasoning. Use cohesive paragraphs inside `Concern` and `Suggestions` whenever the issue needs explanation. Show the missing link, name the affected object, give the minimum repair, and—only if the broader claim remains—one decisive check. The labels are mandatory and exempt from repeated-label lint. Vary paragraph count, openings, and cadence; do not repeat any nontechnical sentence across three comments. Keep resolution conditions as paper-specific observables in the ledger, not report boilerplate.

## Theory, structural, and macro variants

For theory, name the assumption, definition, domain, proof step, equilibrium object, and verbal claim that must share the same scope. Ask for the smallest missing lemma, domain restriction, corrected statement, or counterexample exclusion.

For structural or quantitative work, distinguish identified, calibrated, assumed, validated, and extrapolated objects. Lead with the minimum parameter-to-moment mapping or diagnostic; request one targeted sensitivity only when it can change the counterfactual or welfare ranking.

For macro work, name the aggregate object, accounting or equilibrium relation, shock or policy normalization, units, horizon, information set, and transition or welfare claim that the concern affects. Distinguish accounting decompositions, identified responses, calibrated mechanisms, and model counterfactuals rather than treating each as causal evidence.

## Minor correction

For an objective local reporting, citation, notation, or copyediting issue, use the same fields in one compact paragraph and give the direct correction or exact replacement. Do not add a defense, rebuttal, robustness battery, or resolution heading to a mechanical correction.

Editing-channel comments use this compact correction form by default. If an apparent editing problem changes the scientific interpretation or obscures a load-bearing claim, route it to substance and use the substantive style instead.

## Tone and title rules

- Describe the manuscript object, not the authors' competence or intent.
- Give the title the certainty of the comment. If the body says that the shock may be 100 times too large, the title does not say that it is.
- Use consequence-centered titles; avoid `invalid`, `incorrect`, `severe`, `fatal`, `obvious`, and `fundamental` unless the state is formally proven.
- Do not begin with generic boilerplate such as `As written`, `There seems to be an issue`, or `The document would benefit from`.
- Avoid courtroom phrases such as `the strongest author-side defense` and `supports that defense only to this extent`.
- Preserve uppercase acronyms, proper names, exhibit labels, and mathematical symbols. Never create prose by lowercasing a title.
- Delimit reviewer-authored mathematics explicitly, for example `$R_b$` and `$b_j$`. Do not alter a verified source span merely to add delimiters: the PDF prints a quotation as written and typesets only the math that the source delimits.
- Reserve venue-tier language for posture calibration and an explicitly requested `editing-comments.md` journal-fit addendum; do not insert it into detailed comments.
- Vary length and cadence by severity; do not force every comment through one paragraph mold.
- Prefer collegial, direct sentences over audit narration. The report should sound like advice from an engaged referee, not output from a validation engine.

## Repair and scanability rules

- Put the primary repair before optional strengthening.
- Report your own calculation when it changes how a number reads, also when it favors the paper. If it already answers the test you would ask for, give the answer and its assumptions instead of posing the test. If your script covers two corrections that push in opposite directions, give the combined result.
- Take a printed range or derived number from one stated case and give its inputs. Never join the low end of one case to the high end of another. Record every assumption of a calculation in `tolerance` (`computations.json`) and state it wherever the number appears, in short form in the opening, such as "if the effect stays constant after year five".
- When a repair needs new data, say what those data still could not settle. Do not ask for a new survey round, arm, or larger sample where the design lens says not to.
- In a short manuscript, group small points of the same kind, such as undefined symbols or missing units, in one comment.
- If a repair contains more than three actions, separate minimum repair, decisive check, and optional strengthening.
- Require a resolution condition for every critical or major comment.
- Keep record inventories, derivations, and search logs in evidence artifacts; cite representative examples in the comment.
- Quote the shortest passage that exposes the issue, normally one to three sentences or one equation with its interpretation.
- Use a no-new-data wording or disclosure fix before analysis when it fully resolves claim scope.

## Lint phrases

Remove these repeated constructions from detailed feedback unless they are inside double quotation marks:

- `As written,`
- `A careful reader cannot tell whether the stated claim is supported at the precision and scope presented.`
- `A careful reader may misread the object, unit, comparison, or evidentiary strength at this location.`
- `The strongest author-side defense is that`
- `The checked manuscript supports that defense only to this extent`
- `A proportionate repair is to`
- `leading-field verification requires`
- `the authors fail to` (but `fail to reject` is fine)
- `the authors ignore`
- `There seems to be an issue` and `The document would benefit from`
- the workflow terms listed above, such as `finding ID` or `coverage unit` followed by an ID

Also reject malformed leading acronyms such as `vAR`, `iRF`, `hPI`, `sVAR`, and `fOMC`. Re-read the full detailed-comment section for repeated openings and nontechnical sentences before shipping.

In current comments, reject `Concern` openings that merely announce concern, such as `The concern is`, `The problem is`, `The issue is`, or `This matters because`, and `Suggestions` openings such as `I suggest`, `I recommend`, `To address this issue`, or `A possible fix is`. Reject repeated recommendation sentences; distinct tests, boundaries, and implementation steps are not duplicates, even when they differ in one word, such as the sample, the table, or the cluster level.
