# Exhaustive Audit Protocol

Use this protocol in `full` mode. Keep the editorial synthesis selective while making discovery and the detailed-comment inventory comprehensive. A high count is no reason to drop a comment or shorten its evidence; [comment-style.md](comment-style.md) gives the usual length.

## Contents

- [Comment policy](#1-set-the-comment-policy)
- [Coverage matrix and canonical ownership](#2-build-the-coverage-matrix)
- [Independent candidate generation](#3-generate-candidates-independently)
- [Admission, refutation, and deduplication](#4-admit-real-minor-issues)
- [Ranking and second sweep](#6-rank-all-survivors)
- [Detailed-comment verification](#8-verify-every-detailed-comment)

## 1. Set the comment policy

Record in `run.json.comment_policy`:

- `minimum_target`: the user's requested minimum; use `0` when none is requested. Do not infer a target from paper family or a universal number.
- `maximum`: `null`, retained as the deprecated aggregate cap for compatibility.
- `substance_maximum`: `100`, the author-facing Detailed Comments capacity.
- `writing_maximum`: `30`, the author-facing Detailed Editing Comments capacity.
- `exhaustive`: set `true` only after completing source-derived coverage and any sweep triggered by the conditions below.

A minimum is a search and coverage obligation, not permission to invent issues. The channel maxima are publication capacities, not search limits, targets, or permission to omit: continue discovery until coverage closes, report every verified active issue, and never pad or suppress. If fewer comments survive after the required sweeps, ship fewer and record a source-specific shortfall. If true-root consolidation leaves more than 100 substance or 30 writing survivors, preserve all survivors, record the overflow, and pause completion for explicit user resolution rather than truncating.

## 2. Build the coverage matrix

Build source-derived review units in `review/supporting/evidence/coverage.json` for every material object represented by the authenticated source inventory, including, when present:

- title, abstract, main section, and subsection;
- table, figure, numbered equation, and proposition;
- footnote cluster containing substantive content;
- reference list and data/code availability statement;
- appendix section, table, figure, and technical derivation.

For each unit record `checked_no_issue`, finding IDs, `bounded`, or `not_applicable`, plus its source and anchor IDs. Every internal source—manuscript, appendix, supplement, supplied bibliography, supplied code, and supplied data dictionary—must also appear in the assessment boundary, needs a complete-source `scope` anchor, and has every anchor assigned to a review unit. Equation, table, figure, and code-range anchors also require a matching typed unit; hiding them inside one generic whole-paper row is not coverage. External literature records remain in the separate external-source ledger. This is an anchored completeness guarantee: it does not prove that a defective source manifest discovered every semantic heading or object, so reconcile the manifest inventory against the complete rendered source before declaring it complete.

Record coverage in `review/supporting/evidence/coverage.json` using `assets/coverage.schema.json`. Derive the unit inventory from the source manifest rather than asking the reviewer to attest that it is complete. Record activated inferential burdens, every checked unit, linked finding IDs, and structured second-sweep state. The finalizer writes the readable `coverage.md` from this file; do not write it by hand.

Add one burden-audit row for every row in `run.json.activated_burdens`; the sets must match exactly. That audit, not a paper-family label or a legacy dimension list, is the scope authority. The three separate logical, technical, and methodological views must remain explicit.

When the source inventory contains code or a data dictionary, or when `capabilities.replication_code` is `not_permitted`, `static_only`, or `executed`, activate at least one reproducibility or computational-validity burden and cover every unit derived from those supplied materials in its burden audit. A `not_permitted` review remains bounded rather than inapplicable. `static_only` and `executed` also require typed code units for each inspected code source. Use `not_supplied` only when the source inventory contains no supplied code.

The dimension matrix always records the genuinely general reader/process checks: contribution and literature, reader clarity, claim consistency, terms and variables, review tone, writing and typography, and language mechanics. Add every dimension required by an activated structured claim, analytical, figure, table, replication, or governance audit. The following list is candidate vocabulary, not a universal checklist:

1. contribution and literature positioning;
2. claim-family consistency, qualifier persistence, and claim-evidence calibration;
3. data provenance, linkage, sample, and missingness;
4. measurement and constructed variables;
5. identification, model assumptions, and estimand;
6. estimation, computation, and inference;
7. equations, logic, internal consistency, and units;
8. results, magnitudes, rendered table integrity, and rendered figures;
9. robustness, heterogeneity, mechanisms, and policy claims;
10. reproducibility, documentation, and data/code availability;
11. reader comprehension, terminology and variable definitions, narrative logic, and whether the argument is convincing;
12. title, abstract, structure, writing, tone, typography, notation, and appendix navigation;
13. partitions/regimes, measure algebra, assumption implementation, derived-number traceability, comparison harmonization, timing/test semantics, and availability/exclusivity claims.
14. economic argument chain, object roles, institutional or model benchmark, alternative channels, and contribution after claim narrowing;
15. complete focal-versus-benchmark content, including intervention or protocol stages before each outcome and any co-varying feature that limits component attribution;
16. cross-result coherence across comparisons, populations or domains, horizons, estimands, and logical or temporal order;
17. accounting for objects promised, motivated, preregistered, collected, modeled, or required to interpret another result;
18. comparison-specific magnitude context, feasible support, cell or case support, uncertainty, and economically meaningful benchmarks;
19. transport from the observed sample or model domain to the target population, setting, model class, or policy margin.
20. evidentiary role and diagnostic force: what each load-bearing check can establish, shared failure modes, and which possible results would change the claim or assessment.
21. conditionally activated research integrity, participant protection, registration, sensitive/restricted-data governance, reuse rights, funding, and conflict disclosures.
22. conditionally activated code and replication traceability, safe execution boundary, environment/data availability, stochastic or numerical stability, exhibit reproduction, and failure classification.

Route this vocabulary from source-derived objects and claim-evidence bridges. For example, a proof activates formal objects; an archive activates provenance, selection, chronology, and corroboration; a predictor activates target, information-set, validation, and deployment burdens; a synthesis activates search, inclusion, harmonization, dependence, and selection. Descriptive family/design/branch tags may help readers find those lenses, but they never activate or suppress them. Do not add every candidate row merely to mark it inapplicable. When an explicitly considered object-specific row is `not_applicable`, give a source-specific reason; `N/A` is a positive scope decision, not a failed check or a shortcut.

### Keep one canonical owner for each fact

Coverage breadth must not multiply diagnoses. Use the source manifest for locations, claim families for claim wording and scope, the argument audit for relationships among economic objects, analytical ledgers for formal and computational implementation, and the reader/writing audits for presentation. Other artifacts point to those canonical records rather than paraphrasing them into parallel facts.

The same source defect may appear in several audit views because it has several consequences. Link those views to one root-cause finding when one revision resolves them. Keep separate findings only when the author must make different factual corrections, analyses, or claim choices. Checked-clean and bounded rows document review coverage; they are not author-facing comments. Resolve disagreements among audit views before candidate admission rather than carrying inconsistent versions into synthesis.

## 3. Generate candidates independently

When subagents are available, choose independent roles that cover the paper's actual contribution. The following is a default menu, not a mandatory method template:

- design, methods, and inference when the paper estimates empirical objects;
- data, measurement, and reproducibility when the paper uses data or computation;
- code-to-exhibit mapping and bounded execution when replication materials are supplied and permission allows;
- research integrity, participant protection, registration, and data governance only when source facts activate those burdens;
- prediction, validation, and decision use when the paper reports forecasts or machine-learning objects;
- source selection, chronology, coding, and corroboration when the evidence is institutional, historical, archival, or qualitative;
- search, inclusion, harmonization, dependence, and selection when the paper synthesizes a literature or set of estimates;
- primitives, proofs, equilibrium, and comparative statics when the paper is theoretical;
- calibration, solution, identification, and counterfactuals when the paper is structural or quantitative;
- logic, equations, numbers, and cross-exhibit consistency;
- rendered table contracts and extraction-conflict resolution;
- analytical ledgers for endogenous partitions, measure construction, assumption enforcement, derived calculations, comparison comparability, timing/tests, and exclusivity claims;
- economic-argument and evidence-object audit, including the strongest bypass channel and contribution that survives narrowing;
- intervention-flow or comparison-payload audit when focal and benchmark conditions contain multiple stages or components;
- cross-result coherence, magnitude support, and population/domain transport;
- contribution, writing, and presentation;
- cold-reader claim consistency, terminology, convincingness, and author-facing tone;
- section-by-section completeness reader.

Activate only applicable roles and add paper-specific roles as needed. Give each role the raw manuscript and reconstruction, not the existing candidate list. Ask for a compact candidate row containing the exact location, issue, consequence, minimum repair, strongest author reply, and provisional survival judgment. Do not ask discovery agents to draft author-facing prose, populate the full finding contract, or repeat the reconstruction. Merge only after every independent pass finishes.

Launch roles that share only the completed reconstruction concurrently. Literature/frontier work, internal technical and methodological review, rendered-exhibit review, and writing/reader review can normally proceed in parallel. Serialize a role only when it genuinely requires an output from another role. The coordinator alone writes canonical findings and audit ledgers after collecting all candidate rows.

Build the initial candidate inventory before spending time on full per-finding verification or report prose. Verification may refute or merge candidates, but contract construction must not crowd out discovery. Preserve compact counts and dispositions for rejected and merged candidates so a low final count can be distinguished from premature stopping.

When subagents are unavailable, run the same roles sequentially and keep separate candidate lists until merge.

## 4. Admit real minor issues

Include a minor comment when all are true:

- the evidence and locator are exact;
- the issue is objectively misleading, inconsistent, undefined, incomplete, hard to reproduce, or needlessly difficult for a reader;
- the fix is specific and proportionate;
- resolving it improves correctness, clarity, transparency, or submission readiness;
- the comment does not merely impose taste.

Examples include inconsistent terminology, undefined variables, incorrect cross-references, ambiguous units, incomplete notes, missing uncertainty labels, unsupported abstract language, unreferenced appendix exhibits, and concrete prose that changes interpretation.

Do not include generic requests such as “discuss more literature,” “engage more with the literature,” “add robustness,” “improve writing,” or “provide more intuition” without a precise location, a verified comparator or evidentiary gap where relevant, and a paper-specific purpose.

## 5. Refute and deduplicate

For critical and major candidates, use an independent refuter when possible. For every minor candidate, at least check the surrounding paragraph, notes, relevant appendix, and definitions before keeping it.

Merge candidates only when one root cause produces the same consequence and one fix resolves every occurrence. Keep separate comments when locations require different corrections or when aggregation would hide distinct consequences. List every material location inside the retained finding. Aggregation must not erase evidence, shorten the explanation, or serve only to fit a channel capacity.

Delete:

- issues already addressed in the paper;
- duplicates;
- misunderstandings of the design or field convention;
- speculative objections without discriminating evidence;
- stylistic preferences with no reader or publication payoff;
- demands disproportionate to the issue.
- inherent data limitations that are disclosed and properly bound every material claim.

For every retained data-related candidate, record whether the source is avoidable handling, an inherent limit paired with claim overreach, or unclear. Use the lowest repair that resolves the issue: exact claim edit, disclosure, existing-data diagnostic, targeted sensitivity, and only then new data. Never penalize the paper merely because ideal data do not exist. Objective source-verified copyedits use `counterargument.result: not_applicable`; do not invent an author rebuttal.

## 6. Rank all survivors

Assign unique consecutive ranks `1..N` for every surviving distinct issue:

1. all critical findings (each must be potentially dispositive and essential before submission);
2. major findings, ordered by decision role and consequence;
3. minor correctness and interpretation findings;
4. minor reproducibility, exposition, notation, citation, and presentation findings;
5. informational items only when they require action.

Never interleave severities: every critical finding precedes every major finding, and so on. Within a severity tier, rank by decision role, expected effect on validity and publishability, then by the payoff-to-effort ratio. Use manuscript order only as a tie-breaker. Treat the critical threshold as a substantive, evidence-backed judgment about a central claim and plausible rejection risk; do not promote an issue because it recurs, sounds technical, or helps fill a tier.

## 7. Run the second sweep

Run a cold second sweep when:

- the user requests exhaustiveness;
- a full-length paper yields fewer than the requested minimum;
- any coverage row remains unreviewed;
- one audit dimension yields no candidates despite substantive content;
- candidate overlap suggests one agent dominated the inventory.
- source-derived coverage or an activated burden remains thin relative to the manuscript objects it contains.
- a headline economic link, load-bearing comparison, related-result edge, promised evidence object, headline magnitude, or broad transport claim lacks a source-specific audit row.
- either author-facing channel has reached its capacity; capacity is not evidence that discovery is complete.
- a full review has fewer than 30 substantive survivors after challenge. Run a distinct `low_count_recovery` pass over every applicable unit and burden, looking mainly for minor correctness, definitions, units, cross-references, exhibit notes, and consistency across sections; for a genuinely short paper it may be compact. This is a diagnostic trigger, not a minimum or permission to pad.

The second sweep searches for missed issues; it does not relax the admission standard. Run it as a saturation loop:

1. Re-read every non-excluded coverage unit in paper order, then audit cross-unit links among the abstract, introduction, model or design, equations, results, exhibits, appendix, and conclusion. Do not use the existing finding list as the search outline.
2. Record the sweep scope, all coverage-unit IDs, new surviving finding IDs, and separate refuted, bounded, and merged candidate counts.
3. If any new candidate survives challenge, update the inventory and repeat a complete sweep.
4. Finish only when the last complete sweep covers every non-excluded unit and produces no new surviving finding.

Record every round in `coverage.json.second_sweep.rounds`, set `saturation_reached` only after the zero-new-finding round, and set `new_finding_ids` to the new findings of all rounds together. `rejected_candidate_count` (refuted candidates), `bounded_candidate_count`, and `merged_candidate_count` count only the candidates that the saturation passes raised, not those of the earlier passes. A time, token, or context limit is a boundary or incomplete run, not saturation.

## 8. Verify every detailed comment

Apply the full evidence and locator checks to every comment. For minor substantive comments, the author-reply analysis may be brief but must establish fairness. For objective mechanical corrections, exact source/render verification replaces adversarial rebuttal. Ensure every active ledger item appears exactly once in the appropriate detailed section, in rank order, and in the fix plan. A capacity overflow is a completion pause, never a reason to hide an active ledger item.
