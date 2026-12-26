# Verification Protocol

Run this protocol after drafting and before presenting any output as final.

## Contents

- [Structured finding verification](#1-build-the-structured-verification-ledger)
- [Negative and directional claims](#2-verify-negative-claims)
- [Numerical recomputation](#numerical-recomputation)
- [Literature verification](#4-verify-literature-statements)
- [Artifact consistency](#5-verify-artifact-consistency)
- [Atomic ship gate](#6-atomic-ship-gate)

## 1. Build the structured verification ledger

For every surviving finding, including minor comments, record:

| Check | Result |
|---|---|
| Evidence exists and matches the ledger | pass/fail |
| Locator resolves | pass/fail |
| Quote is verbatim or typed evidence is exact | pass/fail |
| Quote runs to a sentence or clause boundary (or marks omissions) and keeps the words the concern depends on | pass/fail |
| Any contradiction preserves the exact operative words and qualifiers on both sides | pass/fail/not applicable |
| Omission search scope is explicit | pass/fail/not applicable |
| Main text, notes, appendix, and relevant exhibits checked | pass/fail |
| Paper's estimand/design variant is represented correctly | pass/fail |
| Direction, sign, timing, unit, and magnitude are correct | pass/fail |
| Strongest author reply or proportionate fairness check considered | pass/fail |
| Suggested fix addresses the demonstrated threat | pass/fail |
| Reader inference and strongest supported claim are stated correctly | pass/fail |
| Load-bearing terms, symbols, units, domains, and variants are cleanly defined | pass/fail/not applicable |
| Data limitation classified; inherent and properly bounded limitations removed | pass/fail/not applicable |
| Feedback tone is neutral, constructive, and proportionate | pass/fail |
| Severity follows from paper-specific consequence | pass/fail |
| Named external sources verified live | pass/fail/not applicable |
| Report, ledger, and fix plan map consistently | pass/fail |
| Every table finding verified against the rendered page, not extraction alone | pass/fail/not applicable |
| All seven analytical-ledger domains present; adverse and bounded states resolved | pass/fail |
| Every headline claim has a source-specific economic link, object-role map, alternative channel or ordering, and strongest supported contribution | pass/fail |
| Every load-bearing comparison records all differential content before its target object, including intervention prompts, tasks, routing, and timing when applicable | pass/fail/not applicable |
| Cross-result relationships, promised or measured evidence objects, magnitude context, and sample/domain transport are completely reconciled | pass/fail/not applicable |
| Every load-bearing diagnostic is classified by evidentiary role; its shared assumptions, limits, and assessment-changing outcomes are stated without treating nonrejection as proof | pass/fail/not applicable |
| Any activated research-integrity or data-governance concern is source-triggered, current-rule verified when rule-specific, non-accusatory, and limited to the least intrusive disclosure or scope repair | pass/fail/not applicable |
| Any replication conclusion distinguishes static traceability, authorized execution, reproduced output, scientific correctness, package failure, result mismatch, and reviewer-side boundary | pass/fail/not applicable |
| Figure rows are bound to immutable rendered assets whose visible identity matches the declared figure label and PDF page | pass/fail/not applicable |
| Critical/major feedback has a reader decision, minimum repair, and observable resolution condition | pass/fail |
| Alternative repair paths are distinguished from cumulative requirements, and each requested analysis has at least one plausible result that changes the claim or assessment | pass/fail/not applicable |
| Detailed-comment boilerplate and acronym lints pass | pass/fail |

Store the results in `review/supporting/evidence/verification.json`. The finalizer writes `verification.md` from it; do not write that file by hand. Each finding record must identify each evidence item, its evidence representation, the source anchor or computation/external-source record that verifies it, the result, and any boundary. Prose that says a check passed without resolving those links is not verification.

Use the representation-specific rule:

- `verbatim`: compare the exact normalized span with its source anchor;
- `normalized_transcription`: compare the render-visible content and record the permitted normalization;
- `composite_comparison`: verify every component anchor and label the displayed text as a comparison, never a single quotation;
- `reviewer_observation`: resolve to the rendered exhibit or inspected code object and label it as observation;
- `checked_absence`: preserve the searched scope and synonyms;
- `computed_result`: resolve to an immutable computation record, inputs, tool, tolerance, result artifact, and hash.

No free-standing `pass` value can override a failed or missing evidence link.

For a derivation-based finding, preserve enough source and reviewer work for another economist to audit the step: the rendered equation or exact source span plus either a reproducible derivation/computation artifact or a concise corrected derivative or algebraic step. If extraction damage or missing assumptions prevent that check, mark the finding bounded rather than presenting a confirmed error.

State that a proof, derivation, or equation is wrong only when the finding contains one of these:

- an exact counterexample that satisfies every stated assumption and violates the conclusion;
- the step that fails: its premise, the conclusion the paper draws, and the rule that does not allow it;
- the theorem the paper invokes and the specific hypothesis that is not met.

If the objection is a missing condition, quote the line where the paper uses that condition. If no line uses it, drop the finding. A numerical example must satisfy all stated assumptions and stress the disputed step; run it and keep the script and output. The paper's own calibration is a natural first point, but a step that holds there can still fail elsewhere. A floating-point result near equality supports only a candidate, so confirm it with exact numbers or algebra. If the finding contradicts a headline result, derive the result a second time by a different route. Use an independent reviewer for that when delegation is available; otherwise do it as a separate pass and say so. When none of this is available, ask the authors a question about the step instead of calling it an error, and rate it minor unless the answer could overturn a headline result. Keep it `bounded`, and out of the report, only when damaged extraction or unstated assumptions prevent any check.

For every data-related candidate, record whether it is avoidable handling, an inherent limit paired with claim overreach, an inherent and properly bounded limit, or unclear. Remove the third category from active findings. For unavoidable limits paired with overclaim, verify that the requested remedy narrows or clarifies the claim rather than demands unavailable data.

### Check each repair and wording against the whole review

Read `minimum_repair`, `fix.how`, `fix.resolved_when`, and each `recommended_change` as an author would who does exactly what they say. Correct or drop an instruction that:

- would put an error into the paper. Interest on domestic debt, for example, is a transfer from the government to households: it enters the government budget but not the aggregate resource constraint;
- supposes a case that the paper rules out, or a result that it does not show, such as "explain why debt falls" when no debt path is reported;
- asks for a test whose result would have another explanation, such as a second change made at the same time or chance in a single draw. Name that explanation, or choose a test that rules it out;
- asks for an answer that your own computation already gives. State the answer and what it assumes, and ask the author to confirm it;
- can be met without fixing the problem, or cannot be met after fixing it.

Then read every sentence you offer for the paper (`fix.patch`, `fix.claim_narrowing_alternative`, `fair_restatement`, and wording inside a repair or a `recommended_change`), and every strength, beside all critical and major comments:

- It asserts only what the paper or the cited work shows, and no cause, number, sign, or scope that another comment disputes. If there is no result to restate, offer no sentence (in `fair_restatement`, which may not be empty, one with a marked slot) and say what must be shown first.
- A sentence on earlier work names the studies that disagree and keeps the qualification that the comparison row carries.
- The whole sentence, and not only its new half, is true as it would stand in the paper, and it fits the sentences around it. When `before` leaves a neighboring sentence that the change makes wrong, extend `before` to include it.
- All sentences offered for one passage, read in sequence as the author would paste them, state the finding with its uncertainty and not only a limitation, and keep the part that is unfavorable to the paper.

Assume that the author has made the earlier repairs, and ask whether the later ones still hold. A repair that uses the result of another lists it in `fix.dependencies`. If that prerequisite has a lower severity or plan level (P0 to P2), raise its severity and decision role to those of the item that needs it, or merge a small correction into that item. The preflight refuses the link otherwise; do not leave the dependency out. When a comment says that two policies or changes move together, every later run, baseline, and welfare measure names what is held fixed and depends on that comment. When a comment changes the sample, the tests, bounds, and percentages computed on that sample depend on it.

When a sentence names several places, such as "the abstract, the introduction, and the conclusion all rely on this number", check each place and name only those that do. Check that every computed figure carries the assumptions recorded for it in `computations.json`, also in the opening, and do not present as fact what the paper does not say.

## 2. Verify negative claims

For “the paper does not…” or “the authors fail to…” claims:

1. Search synonyms and notation variants.
2. Inspect the main methods/results sections, footnotes, table and figure notes, and relevant appendix sections.
3. Inspect supplied code or documentation when the claim concerns implementation and permission allows.
4. Record what you read in the `scope_checked` field of an `absence_scope` evidence item: sections, notes, exhibits, and appendix parts. In its `content`, say in one plain sentence what the paper leaves out: the report prints that sentence.
5. Run `scripts/query_source.py REVIEW_DIR absence TERM TERM ...` with at least two terms, including a synonym or a notation variant. It searches every supplied source, and for a PDF also the stored text of each page, and lists the pages or sections that mention a term.
6. Read each place listed. If one answers the point, drop or narrow the finding. If not, record the search on the finding itself, beside `evidence`. Give the terms in the paper's language, with any English abbreviation it uses. Give whole words, not stems: a term of more than three characters also matches inside a longer word, as `ratio` does in `calibration`, and each such place needs a reason. One reason may cover several places:

```json
"absence_probe": {
  "terms": ["cluster", "standard error", "robust"],
  "explained": [{
    "locations": ["SRC-01 p. 12", "SRC-01 p. 31"],
    "reason": "These pages describe industrial clusters, not how standard errors are computed."
  }]
}
```

The completion preflight repeats the search and stops on a place that has no reason. The finalizer lists the search in `evidence/verification.md`; the reports for the author do not show it. Text search cannot reach a table or figure that exists only as an image: read the page image and record `"image_checks": [{"exhibit": "Table 3", "note": "what the image shows"}]`, instead of the terms when the claim is only about that exhibit.

If the search is incomplete, replace the claim with a bounded disclosure question or remove it.

## 3. Rebuttal-proof directional claims

Check both sides of any distinction: treatment/control, inflow/outflow, tightening/easing, pre/post, high/low, extensive/intensive, partial/general equilibrium, men/women, or subgroup contrasts. Verify denominators, normalizations, and base periods.

For subgroup, regime, type, or case comparisons, verify whether assignment is fixed, predetermined, selected, contemporaneous, post-treatment, or equilibrium-determined. Check whether units can move across groups and whether the reported comparison combines response with reclassification.

## Numerical recomputation

Do not diagnose a numerical error from mental or hand arithmetic. For identities supported by `scripts/stat_recompute.py`, prepare a JSON check with the exact source locator, run the script, and preserve its input and output in the computation ledger. For other identities, use an auditable computation tool or mark the check bounded. Reconcile source, unit, rounding, transformation, and sample before admitting a machine-reported mismatch.

Give each printed number as a string, exactly as the paper prints it: `"0.10"`, not `0.1`. The script then allows for the rounding of every input and of the reported result. Give counts, sample sizes, and degrees of freedom as JSON numbers, which it takes as exact. The input is `{"checks": [...]}`, and every check also takes `id` and `source_locator`:

| Type | Example |
|---|---|
| `t_from_beta_se` | `{"type": "t_from_beta_se", "beta": "0.034", "se": "0.012", "reported": "2.91"}` |
| `p_from_t` | `{"type": "p_from_t", "beta": "0.034", "se": "0.012", "df": "normal", "reported": "<0.01"}`; or give `t`. `df` is the paper's own, as a number or `"normal"`; `sides` is 2 unless you set 1 |
| `stars` | `{"type": "stars", "beta": "0.031", "se": "0.019", "df": "normal", "thresholds": {"*": 0.1, "**": 0.05, "***": 0.01}, "reported": "***"}`; or give `t` or `p`. Copy `thresholds` from the table note; `""` means no star |
| `ci_from_beta_se` | `{"type": "ci_from_beta_se", "beta": "0.034", "se": "0.012", "critical_value": 1.96, "reported": ["0.010", "0.058"]}` |
| `two_proportions` | `{"type": "two_proportions", "treated_rate": "45.0", "treated_n": 120, "control_rate": "35.0", "control_n": 120, "percent": true, "statistic": "p", "reported": "0.11"}`; or give `treated_count` and `control_count`, or `pooled_rate` and `difference`. `statistic` is `p`, `se`, `z`, or `difference`. `details` lists all of them, as shares between 0 and 1, and the detectable effect for independent observations |
| `share_from_count` | `{"type": "share_from_count", "count": 137, "total": 412, "reported": "33.3"}` |
| `sum` | `{"type": "sum", "values": ["33.3", "33.3", "33.3"], "reported": "100.0"}` |
| `difference` | `{"type": "difference", "first": "0.42", "second": "0.31", "reported": "0.11"}` |
| `percent_change` | `{"type": "percent_change", "old": "1.20", "new": "1.35", "reported": "12.5"}` |
| `f_from_t` | `{"type": "f_from_t", "t": "2.50", "reported": "6.25"}` |
| `residual_df` | `{"type": "residual_df", "n": 412, "parameters": 12, "reported": 400}` |
| `n_drift` | `{"type": "n_drift", "expected": 412, "observed": 398, "reported": -14}` |
| `grim_mean` | `{"type": "grim_mean", "mean": "2.05", "n": 10, "decimals": 2}` |

Omit `reported` to compute a value the paper does not give. Read the status with `interval`, the range the printed digits allow:

- `match`: the reported number can come from these inputs once they are rounded.
- `mismatch`: no unrounded inputs give the reported number. Read `note` first, because it names a cause in the input when there is one.
- `unresolved`: the printed digits, or a missing input, cannot settle it. This is not an error in the paper.
- `recomputed`: nothing was reported to compare with.

The `two_proportions` ranges already cover the usual standard errors, unequal variances, a continuity correction, and an exact test, so a mismatch does not come from the choice among them. An explicit `tolerance` replaces the rounding rule for a single number. Do not run `p_from_t` or `stars` on p-values from a bootstrap, randomization inference, or a multiple-testing adjustment, and do not call a covariate-adjusted, weighted, or clustered estimate wrong because it differs from `two_proportions`.

For `grim_mean`, supply the reported mean, integer sample size, and displayed precision, but omit `reported`: the script tests compatibility with an integer-valued total. Neither `match` nor `mismatch` establishes a manuscript error without reconciling rounding conventions, missingness, weights, non-integer outcomes, and the exact analysis sample.

## 4. Verify literature statements

Open every named source. Confirm metadata and the exact claim attributed. Do not rely on search snippets for nuanced support. If only an abstract is available, narrow the attribution accordingly. Store the stable identifier, URL, access date, supported proposition, and a hashed local snapshot or bounded-access note in the external-source ledger. Apply the recorded outbound-search policy before every query.

## 5. Verify artifact consistency

- Every report issue must cite one or more ledger IDs.
- Every active ledger item must appear exactly once in `Detailed Comments`, in unique consecutive importance-rank order; that order is globally critical, major, minor, then informational, with decision role used only within a severity tier.
- Every essential issue must appear as P0 in the fix plan.
- Every critical issue must be potentially dispositive, essential, and P0; no lower-severity item may precede it within P0.
- Every P0/P1/P2 item must map to an active finding, and every active finding must appear in the fix plan.
- Dismissed or refuted findings must not appear as recommendations.
- Read the opening, the literature section, and all comments together once. No sentence may rely on a number that a comment calls wrong, conflict with the advice of another comment, or date a study differently. Where two comments push an estimate in opposite directions, the review says which way the balance goes, or that it is open.
- When candidates were merged, the distinct point of each survives in the retained comment, or its disposition says why it was dropped.
- Counts and posture must agree across `run.json`, `report.md`, and `findings.json`.
- Full mode must account for every unit and burden in `evidence/coverage.json`, from which the finalizer writes `coverage.md`, and satisfy the recorded comment policy without truncating verified issues. Author-facing channel capacities never authorize stopping discovery or omitting an active finding; unresolved overflow pauses completion.
- Full-mode coverage must record reader clarity, cross-section claim consistency, terminology/variable definitions, data-limitation fairness, review tone, and writing/typographical passes.
- Every table coverage unit must appear exactly once in the separate rendered-table audit. Extraction/render conflicts must be resolved or bounded, and every adverse table state must map to an active finding.
- The analytical audit must contain all seven ledger domains. In v0.2, every evidence locator must bind through `record_ref` to the same canonical record cited directly by its entry, and its source, locator, and representation-appropriate content must reconcile to that record. Every adverse entry or check must map to an active finding; every bounded entry or check propagates to a bounded domain and reciprocal coverage dimension; every bounded or inapplicable domain must explain why.
- New claims-audit v0.2 packages must cover every headline claim in the economic-link ledger and include reciprocal coverage rows for the economic argument, comparison content, cross-result coherence, evidence-object completeness, magnitude plausibility, and population/domain transport. Every adverse state maps to an active finding; a not-applicable state names the absent paper object.
- For each load-bearing evidence object, verify that the prose distinguishes direct evidence, falsification or implication checks, sensitivity, targeted fit, independent validation, numerical diagnostics, and external benchmarks as applicable. A clean diagnostic cannot be described as proving a maintained assumption merely because it fails to reject, and several checks that share the same failure mode cannot be presented as independent triangulation.
- An experimental treatment is the full arm-differential experience through each outcome. Verify the order of prompts, required responses, routing, checks, delays, and platform features before accepting a component-level attribution. Apply the same compound-comparison rule to models, counterfactuals, robustness comparisons, and theory cases.
- Every figure in claims-audit-era output must map to one coverage unit and one or more hash-verified rendered assets. At least one inspected asset must visibly identify the declared figure on a declared source page. A crop filename, ordinal position, caption-only inference, or existence check is not semantic verification.
- The detailed-comment section must follow the reader-decision style: every comment is self-contained, explains the evidence-to-consequence chain in plain language, and makes the repair understandable without consulting a ledger. Critical and major comments have an observable resolution condition, minor mechanics remain proportionate, and machine-like audit narration, compressed shorthand, repeated boilerplate, and malformed acronyms are absent.
- Every synthesis strength, posture rationale, convincingness judgment, principal concern, and upgrade condition must link to existing claim IDs, finding IDs, and/or evidence IDs. Synthesis cannot create unsupported facts or concerns.
- Every claimed arithmetic, statistical, algebraic, simulation, or numerical mismatch must resolve to a computation record with immutable inputs, method, tolerance, output, and artifact hash. Computation-to-finding links are reciprocal. A clean audit-only computation is allowed only under computation schema v0.2 when its reciprocal `audit_links` name the analytical or magnitude row that canonically cites it. A prose description of hand arithmetic is insufficient.
- Every quote-like display must be generated from an evidence record whose representation permits quotation. Reviewer observations, comparisons, computations, and checked absences render as unquoted evidence notes; their typed representation remains available in canonical state without an author-facing bracket label.
- Every requested additional analysis must have an assessment-changing branch. When claim narrowing, reframing, analysis, new evidence, or redesign are alternative ways to close one finding, the report and fix plan must identify the minimum path and must not require all alternatives cumulatively.
- Every activated research-integrity or data-governance finding must resolve to a source fact and scoped absence search. Never infer misconduct or illegality from missing prose; verify venue-, registry-, provider-, or jurisdiction-specific requirements from current official sources or mark specific compliance bounded.
- Every code or replication finding must record whether it arose from static inspection or authorized execution, the execution boundary actually used, data and environment availability, and the command/output or source anchors supporting it. A successful run does not certify scientific correctness, and a failed run must be reconciled against environment, data, dependency, resource, randomness, and reviewer-side limits before it becomes a package defect.

## 6. Atomic ship gate

Pass only when every surviving detailed comment passes all applicable checks. A minor comment may use a shorter fairness analysis than a major finding, but its evidence, locator, issue, fix, and verification must still pass.

On failure:

- correct the evidence or wording;
- downgrade the severity;
- convert the claim to an unresolved question; or
- remove it.

Set `run.json.status` to `verification_failed` until the corrected artifacts pass. Never hide a failed check in an appendix while presenting the report as final.

Use one finalization command for the current contract. It must stage the generated files, deterministic all-in-one PDF, and completed run state; reject symlinked or escaping paths; run every gate; replace each generated artifact atomically; attempt rollback on ordinary failures; and write the hash receipt last so an interruption cannot leave a receipt-valid partial package. Verify that a second PDF render is byte-identical, that all manifest documents appear, and that representative rendered pages contain no clipping, overlap, missing glyphs, or broken quotes or tables. Do not claim filesystem-wide multi-file atomicity. A caught failure must restore the prior generated package; a process kill or power loss may require rerunning finalization, but cannot leave a valid receipt for mixed bytes. Do not hand-edit a generated report after finalization; change canonical state and finalize again.
