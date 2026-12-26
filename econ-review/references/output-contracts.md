# Output Contracts

Use `findings.json` as the canonical detailed state. Paths in this reference are relative to the canonical package root, which new runs place at `review/supporting/`. Contract v0.4 adds source-grounded evidence, compositional audit burdens, canonical paper order, structured verification/computation/external-source records, and fail-closed finalization while retaining the v0.3 referee presentation. Derive `synthesis.json`, the substance `report.md`, companion `editing-comments.md`, unified `fix-plan.md`, and deterministic `paper-review.pdf` from canonical state. Existing v0.1–v0.3 reviews remain valid under their declared contracts without migration.

The clean parent delivery contains only `review/README.md`, `review/paper-review.pdf`, `review/reports/`, `review/supporting/`, and any Review Desk files the author saved there for the next round (`review-actions.json`, `revision-tasks.json`, `revision-agent-brief.md`, `revision-response.json`), which finalization leaves in place. Any other file in the folder stops finalization before it changes anything. The PDF is the primary reader artifact and includes only author-facing documents indexed by `review-manifest.json`: the referee report, editing comments when present, revision plan, prior-round progress when present, and a deliberately written plain-language supplementary summary when it materially helps the author. Coverage matrices, source ledgers, package checks, raw JSON, anchors, hashes, schemas, gates, and receipts remain under `supporting/` for later agents and validation. Selecting the whole parent folder in Review Desk still works because the viewer discovers the nested review state automatically.

The installed schemas and validator support v0.4, v0.3, v0.2, and legacy v0.1. New reviews use v0.4. Select the contract explicitly in `run.json`; never relabel an existing review merely to obtain a new presentation or trust marker. Current full v0.4 finalizations use receipt schema v0.3 and carry `structured_audit_v02` plus `burden_coverage_v02`; they require candidates, claims, analytical-audit, coverage, external-sources, and writing schemas v0.1, v0.2, v0.2, v0.2, v0.4, and v0.4 respectively, plus figures v0.2 whenever figures are present and tables v0.2 whenever tables are present. Current quick finalizations use receipt schema v0.2 without either full-review gate. Immutable v0.4 receipt schemas v0.1 and v0.2 remain readable and verifiable under the guarantees that created them; they do not acquire the newer trust claim unless regenerated.

## Contents

- [Files to write by hand](#files-to-write-by-hand)
- [Rules that join the files](#rules-that-join-the-files)
- [Allowed values](#allowed-values)
- [`README.md`, run state, actions, and manifest](#readmemd--v03v04-start-here-page)
- [Prior-round reconciliation](#prior-round-reconciliation--optional-v04-round-state)
- [`paper-review.pdf` and the clean reader delivery](#paper-reviewpdf-and-reader-delivery)
- [Canonical findings and synthesis](#findingsjson)
- [Substance and editing comments](#reportmd--v03v04-substance-report)
- [Revision plan](#fix-planmd)
- [Evidence files](#evidence-files)
- [Ship gate](#ship-gate)

## Files to write by hand

All paths are under `review/supporting/`. Schemas are in `assets/`, and a finished example of every file is in `assets/examples/quick/` or `assets/examples/full/` ([which one to open](../assets/examples/README.md)). Open the example of the file you are about to write, copy its structure, and replace every value.

| File | Quick | Full | Help |
|---|---|---|---|
| a copy of the manuscript, for example `sources/paper.md` | yes | yes | for a PDF, `scripts/pdf_ingestion.py` makes it |
| `run.json` | yes | yes | `run.schema.json` |
| `evidence/source-manifest.json` | yes | yes | `scripts/propose_source_inventory.py` prints anchors and hashes for Markdown and LaTeX, once the file has a row for the source; for a PDF, start from the `source-manifest.generated.json` that ingestion writes |
| `evidence/reconstruction.md` | yes | yes | |
| `evidence/claims.json` | `claim_families` only | yes, schema v0.2 | `scripts/propose_source_bindings.py` prints exact text and locators. `claims.schema.json` describes the full file; a quick file needs only `schema_version`, `review_id`, and `claim_families` with `id` and `anchor_ids` |
| `evidence/external-sources.json` | yes; may record that no search was made | yes, schema v0.4 | `scripts/capture_external_source.py` writes each source record |
| `evidence/computations.json` | yes; may be an empty list | yes; may be an empty list | `computations.schema.json` |
| `findings.json` | yes | yes | `findings.schema.json` |
| `synthesis.json` | yes | yes | `synthesis.schema.json` |
| `evidence/verification.json` | yes | yes | `verification.schema.json` |
| `evidence/candidates.json` | no | yes | `candidates.schema.json` |
| `evidence/coverage.json` | no | yes | `scripts/propose_source_inventory.py` prints the `source_inventory` rows |
| `evidence/reader-claim-audit.md` | no | yes | |
| `evidence/figures.md` and `figures.json` | no | yes | rows to copy: `assets/examples/exhibit-rows.json` |
| `evidence/tables.md` and `tables.json` | no | yes | rows to copy: `assets/examples/exhibit-rows.json` |
| `evidence/analytical-audit.md` and `analytical-audit.json` | no | yes | `analytical-audit.schema.json` |
| `evidence/writing.md` and `writing.json` | no | yes | `writing.schema.json` |

A later round adds `evidence/prior-round/` and `evidence/round-reconciliation.json`. `scripts/round_reconciliation.py --start` copies the first and drafts the second, as [revision-cycle.md](revision-cycle.md#3-next-round-intake) describes; `assets/examples/round-reconciliation.json` is a finished one. `evidence/handoff-summary.md` is optional.

Never write these by hand; the finalizer writes them from the files above, and they do not need to exist before it runs: `README.md`, `report.md`, `editing-comments.md`, `fix-plan.md`, `paper-review.pdf`, `review-manifest.json`, `finalization.json`, `evidence/sources.md`, `evidence/verification.md`, `evidence/coverage.md`, `evidence/round-reconciliation.md`, `evidence/pdf-render-profile.json`, and everything in `review/` outside `supporting/`. To change what they say, change the file they are made from.

## Rules that join the files

Each file can match its schema and the package can still fail. These are the rules that connect one file to another. Rules marked *full* apply only in full mode.

**Sources and anchors**

- Paths in the package are relative to it, so the manuscript is copied in. Its ID, path, and SHA-256 are the same in `source-manifest.json` and `run.json.assessment_boundary.sources`.
- An anchor counts characters, not bytes, from zero in the decoded text, with its line ends as they are. Its hash is the SHA-256 of that stretch of text in UTF-8.
- Use one anchor of kind `scope` for each complete source. Only a `scope` anchor supports a statement that something is missing.
- The ID of a source, anchor, claim, or finding is a prefix and a number of at least two digits: `ANC-01`, `EXT-01-SUP-01`; `CND-001` needs three. An evidence ID may end in letters (`EVD-LOGIC-01-A`), and a coverage unit has a lowercase name (`setup-result`).
- Every JSON and Markdown file you write is UTF-8 with LF line ends. Copy the manuscript unchanged.

**Evidence and verification**

| Evidence `type` | `representation` | It also needs | `check_type` in `verification.json` |
|---|---|---|---|
| `quote`, `equation`, `table_cell`, `code` | `verbatim` or `normalized_transcription`; `reviewer_observation` for a description | `anchor_id`. A verbatim `content` is the whole text of the anchor, so make a narrower anchor instead of quoting part of one | `exact_source_span` |
| `figure` | `reviewer_observation` | `anchor_id` | `source_hash` |
| one of the above, joining two or more passages | `composite_comparison` | `anchor_ids` instead of `anchor_id`; `content` starts with `[Reviewer comparison]` | that of its `type`, once for each anchor |
| `absence_scope` | `checked_absence` | the `scope` anchor; `content`, one plain sentence that says what the paper leaves out; `scope_checked`, the parts read. The words searched go in the finding's `absence_probe.terms` | `checked_absence` |
| `computation` | `computed_result` | `computation_id`; the computation names the finding in `finding_ids` | `computation` |
| `literature` | `reviewer_observation` | `source_record_id` and `support_record_id`; `content` repeats that record's `proposition`; the record names the finding in `finding_ids` | `external_source` |

- In a row taken from the manuscript, `source` is the source's ID or its `path` in `source-manifest.json`: for a PDF the original PDF, never the extracted Markdown. A computation row has `evidence/computations.json` there, and a literature row the `EXT-` ID.
- Every evidence row, including a computation or a literature record, needs at least one filled field in `locator`. It names the place in the manuscript that the evidence is about.
- `verification.json` has one record for each active finding and a check for each evidence row, with the same IDs. A comparison has one check for each of its anchors.

**Findings, run, and synthesis**

- Links go both ways. If a finding names a claim or a candidate, that row names the finding, and if a coverage, exhibit, analytical, or writing row names a finding, the finding is active and verified. The one exception is a comment that the author set aside in this or an earlier round: such a row may name it, because the paper still has the problem.
- `critical` requires `potentially_dispositive`. `essential` is `true` exactly when the role is `potentially_dispositive`. Findings in the writing channel are `minor` or `info`. Only an objective writing correction may have the counterargument result `not_applicable`.
- `related_locations` includes the first location. Write a page there as `PDF p. 9`, like the headings. Its entries over all active findings add up to `run.json.finding_granularity.occurrence_count`, and the counts by severity match the findings.
- `run.json.telemetry` must exist. `review_timing.py` creates it; add the names of the `passes` you completed and `agents_spawned`.
- Every `potentially_dispositive` finding belongs to a principal concern. `other_major_finding_ids` lists exactly the `posture_material` findings that no principal concern covers; a finding with any other role is rejected there, even if it is major. At least one strength is required.
- The `decision_effect` of a concern is `potentially_dispositive` when any of its findings is, and otherwise `posture_material`. `review_posture` is `not_assessed` when neither a venue nor a tier was named.
- A finding with `data_limitation: inherent_but_claim_exceeds` needs two `quote` rows: the paper's own disclosure of the limit, and the claim that goes beyond it. Its repair may not require new data, and `fix.claim_narrowing_alternative` is filled.
- Every statement in `synthesis.json` appears word for word in one `support_mappings` row. A strength maps to claims only.

**Claims and terms** (*full*)

- An occurrence repeats the `text` and `locator` of its anchor. The `anchor_ids` of a claim family are the anchors of its occurrences, no more and no fewer.
- A term's `label` must appear in the text of its first-use anchor, and `first_use` repeats that anchor's locator. The matching row in `terminology_inventory` uses the same anchors.
- A clear reader or term row and a `consistent` group cite the `scope` anchor as `checked_absence` in addition to their direct support. An `undefined` term and a `checked_clean_group` of mechanics cite it too.
- A claim with `literature_facing: true` appears in `external-sources.json.frontier_audit.claim_assessments`.

**Rows that name a finding or a claim** (*full*)

- A reader, term, or writing row cites, for each finding it names, one of that finding's evidence rows: `{"kind": "finding_evidence", "id": "EVD-LOGIC-01-A", "purpose": "direct_support"}`. A `reviewer_observation` does not count as support there. For each claim it names, it cites an anchor of that claim family.
- Each reference in a row, also the one to the `scope` anchor, needs an anchor that belongs to one of the row's coverage units, so list the `scope` anchor in each unit that needs it.
- An argument or analytical row cites evidence of each finding it names, and a clean row names none. The matching row in `coverage.json.dimensions` names the same findings as all of those rows together.
- In an analytical locator, a computation has `source` `evidence/computations.json`, its ID as `locator`, its `result` as `content`, and `anchor_id` `null`. A published source has `evidence/external-sources.json`, its `EXT-` ID, and one supported proposition.

**Coverage and candidates** (*full*)

- `coverage.json.dimensions` always contains `contribution-literature`, `reader-clarity`, `claim-consistency`, `terms-variables`, `review-tone`, `writing-typography`, and `language-mechanics`; none of these may be `not_applicable`.
- The claims audit adds `economic-argument-chain`, `intervention-comparison-content`, `cross-result-coherence`, `evidence-object-completeness`, `magnitude-plausibility`, and `population-claim-transport`. The analytical audit adds `partition-regime`, `measure-algebra`, `assumption-implementation`, `derived-number-traceability`, `comparison-harmonization`, `timing-test-semantics`, and `availability-exclusivity`. These may be `not_applicable` with a reason.
- `branches_applied` lists every `branch` that a dimension uses, including `universal`.
- Each row in `run.json.activated_burdens` has a row in `coverage.json.burden_audits`. `logical_validity`, `technical_validity`, and `methodological_validity` are always decided, and each is its own parent.
- `candidates.json` has completed `source_order`, `cross_unit`, and `saturation` passes, plus `low_count_recovery` with fewer than 30 substantive findings. The last two cover every unit and every active burden, and each saturation pass has its row in `coverage.json.second_sweep.rounds`. At the end, `required`, `completed`, and `saturation_reached` in `second_sweep` are `true`, and so is `run.json.comment_policy.exhaustive`.

**Literature**

- `stable_id` is one of the source's identifiers, written as `scheme:value`, for example `doi:10.1000/xyz`.
- When only the abstract was read, `proposition` repeats the saved excerpt word for word.
- Write the finding before you run the capture tool for a source that supports it, because the tool checks `finding_ids`.
- For an undated manuscript, use the review date as the cutoff with status `estimated`, and say so in `basis`.

## Allowed values

The schema of each file lists every allowed value. These are the lists that most reviews need:

| Field | Values |
|---|---|
| `target.tier` | `top-general`, `leading-field`, `standard-field`, `regional-specialized`, `unspecified` |
| `assessment_boundary.sources[].status` | `fully_read`, `partially_read`, `unreadable`, `not_opened` |
| `assessment_boundary.appendix` | `fully_read`, `partially_read`, `not_available`, `not_assessed` |
| `review_posture` | `reject`, `weak_r_and_r`, `strong_r_and_r`, `accept`, `not_assessed` |
| `critique_basis` | `formal_or_computational_error`, `identification_or_inference`, `avoidable_data_handling`, `claim_exceeds_evidence`, `internal_inconsistency`, `reader_clarity`, `reporting_or_reproducibility`, `contribution_or_positioning`, `other` |
| `repairability` | `within_current_design`, `claim_narrowing`, `additional_analysis`, `new_evidence`, `redesign`, `unclear`, `no_clear_fix` |
| `confidence.level` | `high`, `medium`, `low` |
| `counterargument.result` | `survived`, `weakened`, `refuted`, `not_run`, `not_applicable` |
| `fix.strategy` | `correct_error`, `add_analysis`, `improve_validation`, `clarify_or_disclose`, `narrow_claim`, `reorganize_or_rewrite`, `provide_reproducibility`, `redesign`, `other` |
| `claim_type` | `contribution`, `priority`, `novelty`, `attribution`, `literature_coverage`, `citation_support`, `contradiction_or_replication`, `other` |
| `claim_assessments[].assessment` | `supported`, `supported_if_narrowed`, `positioning_incomplete`, `materially_overstated`, `contradicted`, `bounded` |
| `relation_type` | `closest_antecedent`, `material_overlap`, `adjacent_contribution`, `method_or_data_precedent`, `contradictory_result`, `replication`, `background`, `other` |
| `materiality` | `material`, `adjacent`, `context`, `not_material`, `unresolved` |
| `materiality_effect` | `changes_priority`, `changes_credit`, `narrows_contribution`, `changes_interpretation`, `context_only`, `none`, `unresolved` |
| `temporal_relation` | `predates_cutoff`, `contemporaneous`, `postdates_cutoff`, `unknown` |
| `citation_status` | `cited_fairly`, `cited_incompletely`, `mischaracterized`, `not_cited`, `not_applicable`, `unknown` |
| `recommended_actions` | `compare_directly`, `add_citation`, `narrow_claim`, `correct_attribution`, `clarify_difference`, `merge_version`, `no_action`, `resolve_access` |

## `README.md` — v0.3/v0.4 start-here page

Generate this author-facing landing page from `run.json`, `synthesis.json`, `findings.json`, and the available human-readable artifacts. It must show the reviewer posture (after the technical verdict when the posture is `not_assessed`; the delivery `README.md` does the same), active comment counts, reading order, principal concerns, a concise three-line account of what was and was not checked, and a file map. Keep the full assessment boundary in canonical state; do not reintroduce an `Assessment Boundary` section into either author-facing report.

State plainly that the Markdown reports and plan are complete without the optional local viewer. Explain that checking a plan item records author progress but does not close a finding: later review must verify the `resolved_when` evidence. If `review-actions.json` is used, gloss author dispositions in ordinary language and point to the handoff protocol.

## `paper-review.pdf` and reader delivery

Generate `paper-review.pdf` deterministically from the synchronized author-facing manifest documents after the Markdown reports and plan. Its cover contains only the clean manuscript title from `run.json.paper_title`, “Referee Report,” and the assessment date. Do not add a generic product title, execution mode, audience label, recommendation, comment count, workflow explanation, or summary card to the cover. Use the manuscript title as the PDF title metadata and “Referee Report” as its subject; keep product, mode, and audience labels out of metadata as well.

The visible table of contents must be useful without becoming an index of comments. Include every reader-facing document and selected level-two sections that help the author navigate the review, such as Overall Assessment, Main Grounds, Detailed Comments, Highest-Return Editing Revisions, Detailed Editing Comments, and the P0/P1/P2 revision-plan sections. Include prior-round progress when present. Exclude individual comments and lower-level audit headings from the visible contents; deeper PDF bookmarks may remain useful. Preserve quoted evidence, comment field order, tables, lists, code or equations, headings, and page numbers. Never include internal audit documents or raw state.

Keep `Status` as the last field in Markdown and Review Desk, where it supports the revision cycle. Omit the repeated `Status: [Pending]` line from the static PDF because it cannot update there and makes a finalized report look unfinished.

The controlled Markdown emitter and professional LaTeX template are the preferred path. In `auto` mode, use a compatible LuaLaTeX toolchain or explicitly installed Tectonic renderer when available and record the selection in an internal renderer profile. Use the maintained ReportLab implementation only when no supported TeX renderer is available. Once a TeX renderer has been selected, a conversion or compilation failure stops finalization and leaves any prior verified PDF untouched; never hide the failure by switching to ReportLab. There is one exception: when TeX lacks a package or font, `auto` uses ReportLab and prints a note. A letter that no font of the PDF has, and any Arabic or Hebrew letter, stops finalization, and the error names the place; another missing sign gives a note. Pandoc is neither bundled nor required. Keep the renderer profile, engine/version details, template identity, and compilation diagnostics in internal supporting state; do not expose them in the cover, contents, reports, or reader landing page. `--check` reuses the recorded renderer profile rather than auto-selecting another backend and must reproduce the accepted artifact. No installer or report-generation command may install or alter a system TeX distribution automatically. Explicit math spans reach TeX verbatim, so the renderer accepts only allowlisted math-typesetting commands (symbols, operators, fonts, accents, delimiters, and the `aligned`/`cases`/matrix environments) that typeset cleanly in both bundled math fonts. Before compilation it rejects any span containing `@`, `^^`, a file, Lua, category-code, or expansion command, or a command that builds another command's name from its argument (`\not`, `\smash`), and any span with a bare `%` or `#` (write `\%`, `\#`) or unbalanced braces; rewrite a rejected span as prose or standard math rather than weakening the check. Common rewrites: `\not\in`, `\not=`, `\not\le` become `\notin`, `\neq`, `\nleq`; drop `\tag{...}` and give the equation number in prose; write accented letters inside `\text{...}` as Unicode characters (`é`, not `\'e`); replace `\Box`, `\square`, `\checkmark`, and other symbols the template cannot typeset with words. A quotation may not be reworded, so inside a block quote or quotation marks a rejected span prints as its TeX source and does not stop the run.

For a new run, finalize the canonical `review/supporting/` package. Finalization automatically projects its PDF and Markdown reader copies to the parent while leaving machine state and evidence nested. For an immutable legacy package whose receipt predates PDF delivery, render the PDF only into a separate reader delivery; do not add it to the frozen canonical directory or rewrite old schemas. The parent delivery is rebuildable and is not itself the canonical signed state. Never delete or flatten `supporting/` merely to make the file browser look cleaner.

## `run.json`

Validate against `assets/run.schema.json`. Record:

- schema version and run status;
- a clean, nonempty `paper_title` verified against the manuscript; current finalization fails if the value is missing, generic, equation-derived, or an extraction artifact;
- legacy `mode` plus explicit `requested_mode` and `delivered_mode`, target venue/tier, `paper_family` (lowercase words joined by hyphens), and detected designs. Keep `mode` equal to `delivered_mode`. Ordinarily the two explicit modes match and `mode_transition` is `none`. A failed full review remains failed; a separately delivered quick replacement uses a new `review_id`, records `separate_quick_after_failed_full`, names the failed review in `transition_source_review_id`, and explains the transition. Never mutate the failed full package into quick mode;
- `requested_addons`: an explicit inventory of optional author-facing analyses; current full reviews use `[]` when none were requested and add `journal_fit` only after an explicit venue-analysis request;
- source inventory and assessment boundary;
- identity handling (`identity_minimized`, `blinded`, or `not_applied`);
- stage states and lenses loaded. `gates_loaded` lists design lenses by file name under `references/gates/` without the extension, for example `did`; use `[]` when none applied;
- literature and code-execution availability;
- counts by severity and verification state;
- `finding_granularity`: `one_per_defect`, `one_per_occurrence`, or a clearly named consolidation policy; exact active defect, occurrence, and evidence-record counts; and `related_locations` as the occurrence ledger. Consolidation may reduce finding count but never discard a checked occurrence or its location;
- `provenance`: the source revision/digest and dirty state when available; operating system and runtime versions; package versions; renderer, semantic, and OCR backends; exact invocation; model/prompt identities when exposed; and the observed agent count. Use explicit `null` only when a value truly cannot be observed. The package hash binds this record;
- `comment_policy`: requested minimum target; deprecated aggregate `maximum: null`; author-facing `substance_maximum: 100` and `writing_maximum: 30`; and exhaustive-coverage state. Channel maxima are publication capacities, not search limits or targets. Discovery continues to source/burden closure, and unresolved overflow blocks completion rather than truncating active findings. Bounded quick and legacy contracts retain their declared behavior.
- for v0.4, `activated_burdens`: a precise row `id`, one stable conceptual `parent_id` from the design audit, object type, `active`/`not_applicable` state, activation basis, source/claim/required-omission triggers, and a reason for every `not_applicable` burden. The parent classifies the row; do not add a duplicate alias or parent row. Completed full runs must decide and self-parent `logical_validity`, `technical_validity`, and `methodological_validity` explicitly.
- for completed split-report runs, `telemetry`: the names of passes actually completed, the number of agents spawned, observed wall-clock/token counts when the runtime exposes them, and per-stage elapsed seconds recorded by `scripts/review_timing.py`. Use `null` for unavailable timing or token counts; never estimate them. Start timing after `run.json` exists, use one coordinator to record stage transitions, transition to `delivery` before finalization, and let the finalizer complete the timing transaction.

Do not fabricate a manuscript, source-tree, version, timing, model, or prompt value. Record unavailable provenance as `null`.

Within the assessment boundary, use `not_present` for figures or equations only after the complete rendered paper has been checked and the absence confirmed. Use `not_assessed` when the check was not performed; never collapse these two states. When the paper mentions figures that the supplied file does not contain, use `not_present` and say so in `notes`.

## `review-actions.json` — optional author-response sidecar

Validate a supplied or viewer-exported handoff against `assets/review-actions.schema.json` and follow [review-actions-handoff.md](review-actions-handoff.md). This sidecar records author dispositions, personal P0/P1/P2 priorities, reviewed state, optional notes, timestamps, and append-only history. It does not alter `findings.json`: `ready_for_recheck` and `challenged` request another review; they are not verified resolution or counterevidence. `deferred` remains open until a later review verifies otherwise. `not_relevant` and `not_addressable` remain auditable but suppress that exact finding ID from the next-round active reports, queue, and plan. Keep `run.review_id` stable only across intentional rounds on the same manuscript lineage, and keep a finding ID only for the same underlying issue.

## Revision-agent handoff — optional iterative sidecars

Review Desk exports `revision-tasks.json`, `revision-agent-brief.md`, and `revision-response.template.json` from the same committed action snapshot after the user works through the comments. Validate the task payload against `assets/revision-tasks.schema.json` and the returned response against `assets/agent-response.schema.json` through `scripts/validate_revision_handoff.py`. The task payload binds the exact BOM-free UTF-8 `findings.json` bytes by SHA-256, exact finding IDs, reviewed states, user comments, personal priorities, canonical issue/evidence/repair text, and a stable plan ID. `handoff_ready` is true only when every comment is reviewed, every active task has a P0/P1/P2 priority, and every active or excluded comment has a nonblank user note. Deferred and excluded comments appear only in its excluded appendix.

An implementation agent returns `revision-response.json` with the same plan and review identities, exact task IDs, direct responses, changed files and locations, checks, results, and blockers. `changed`, `response_only`, `partial`, and `blocked` describe the agent's work; none is reviewer resolution. Follow [revision-cycle.md](revision-cycle.md): inspect the revised source and closure condition independently, adjudicate every prior active finding, then run a fresh exhaustive review for new or repair-induced problems.

## Prior-round reconciliation — optional v0.4 round state

Activate this contract only for an intentional later round on the same manuscript lineage. The round has its own review folder, and the folder of the finished round is never changed. `scripts/round_reconciliation.py --start` stores immutable copies of the prior `findings.json`, exported `review-actions.json`, `revision-tasks.json`, optional `revision-response.json`, and the prior round's own reconciliation directly under `evidence/prior-round/`, and prints the paths to declare in `run.json.prior_round`. Do not point at mutable files outside the package.

Create `evidence/round-reconciliation.json` against `assets/round-reconciliation.schema.json`. Bind every snapshot by raw SHA-256 and the task plan ID. Record one reviewer-owned adjudication for each prior plan row in plan order, then list every genuinely new current finding ID. The adjudication may use `resolved`, `partly_resolved`, `unchanged`, `superseded`, or `user_excluded` only under the evidence rules in [revision-cycle.md](revision-cycle.md). Always include `successor_consolidations`; use `[]` when every successor has one prior owner. If a current finding consolidates two or more superseded prior findings, add one row naming that current ID, every contributing prior ID in plan order, and the reason for consolidation. The validator rejects undeclared repeated successors, partial membership, duplicate declarations, unknown IDs, and consolidation members whose outcomes are not `superseded`. Exact user exclusions remain successor-free. `closed_findings` carries every comment closed before the prior round, so that none can return as new; it must match the prior round's reconciliation. An implementation-agent status is evidence about attempted work, never the outcome. Preserve user and agent prose in their hashed snapshots rather than duplicating it in reviewer-authored reconciliation fields.

Generate `evidence/round-reconciliation.md` deterministically from the reconciliation and its bound snapshots. It is a human-facing overview document titled “What changed since the prior review.” For each earlier comment it shows the issue title and text, the author's exact instruction, and—when supplied—an ordinary-language implementation update, exact response, and reported changed locations, followed by a clearly separate reviewer conclusion, rationale, related current-comment titles, and checks. Consolidated successors and genuinely new comments appear by title. Do not expose finding IDs, plan bindings, schema or hash language, outcome enums, agent-status enums, anchor IDs, or computation IDs in visible prose. Preserve stable IDs and enum bindings only in canonical JSON and hidden HTML comments, which the PDF renderer removes. Also omit event histories and unrelated response metadata. Declare the document once in `review-manifest.json`, after `report.md` and before the editing comments and revision plan in reader order. The referee-report opening gives only resolved, still-active, user-excluded, and new counts plus a link to this document. The PDF and clean delivery include the same readable projection. IDs that were resolved, superseded, or set aside in any earlier round cannot return as active findings; a materially different concern uses a new ID. When the author set a critical or major comment aside, the verdict says so.

## `review-manifest.json` — v0.3/v0.4 document index

Validate against `assets/review-manifest.schema.json`. Contracts v0.3/v0.4 require the manifest; older packages use conservative standard-path discovery. List every author-facing Markdown report or plan intended for the local viewer with a stable ID, title, group (`overview`, `reports`, or `plan`), safe package-relative path, and order. Include the generated `README.md` as the first overview document. Use group `audit` only for backward compatibility; current generators keep those documents internal and the PDF/viewer do not expose them. A useful paper reconstruction or exhibit summary must be rewritten for the author and declared as a report, not linked directly from an internal matrix or ledger. Never list a manuscript or confidential file merely to make it deployable.

## `findings.json`

Validate against `assets/findings.schema.json`. Use stable IDs with informative prefixes such as `LOGIC-01`, `DESIGN-01`, `INFER-01`, `CLARITY-01`, `CONTRIB-01`, or `REPRO-01`.

Each finding must contain:

- a unique consecutive `importance_rank` determining the default report and viewer order. Assign it by severity first (`critical`, `major`, `minor`, `info`), then decision role, paper-specific consequence, and repair payoff; use manuscript position only as a final tie-breaker. A critical finding is a verified issue that can invalidate or make uninterpretable a central claim and could plausibly drive rejection. It must be potentially dispositive, essential before submission, and reviewer P0. Do not infer or upgrade severity from keywords, occurrence counts, quotas, or the desired recommendation;
- a paper-appropriate dimension label, severity, status, and essential flag. Dimension labels are intentionally open-ended so empirical, descriptive, experimental, structural, quantitative, macro, theoretical, and mixed papers are not forced into an irrelevant taxonomy; use stable descriptive labels such as `measurement`, `identification`, `proof`, `computation`, `interpretation`, `writing`, or `reporting`;
- `critique_basis`, identifying whether the concern is a formal error, identification/inference issue, avoidable data handling, claim overreach, internal inconsistency, reader-clarity problem, reporting/reproducibility issue, or contribution issue;
- `data_limitation`, classifying the concern under the reader-claim audit. Never leave an inherent, properly disclosed, claim-bounded limitation active;
- `claim_ids`, linking claim-related findings to the canonical claim-family audit, and `reader_effect`, stating what becomes unclear, inconsistent, overstated, or unconvincing for a reader;
- paper-specific issue and consequence;
- one or more typed evidence records;
- support state;
- confidence and what would change the assessment;
- strongest author reply, search scope, and completed fairness result for every substantive finding. A minor substantive finding may use a brief check. An objective source-verified mechanical correction records fairness as `not_applicable` rather than inventing an author-side defense;
- a proportionate fix strategy, effort, dependency, publishability rationale, and `resolved_when` condition stating the observable evidence that closes the comment, plus structured flags for whether the primary repair requires new data and whether the current design can support it. If an inherent data limit only creates claim overreach, require a no-new-data claim-narrowing alternative rather than requesting unavailable data;
- verification state.

Split-report contracts route each finding with `report_channel`:

- `substance` (the default): design, identification, theory, inference, results, contribution, reproducibility, load-bearing clarity, misleading expression, and citation-support problems;
- `writing`: grammar, spelling, article usage, language mechanics, terminology or label consistency, exhibit presentation, and optional style.

When in doubt, use `substance`. A writing problem that obscures the science and a citation that does not support a load-bearing claim are substantive. Contract v0.1 omits this field and keeps its existing report behavior.

Use `null` for genuinely inapplicable patch or refutation fields; do not use placeholder prose.

Contracts v0.3 and v0.4 require `title`, `decision_role`, and `repairability` for every finding. Use `decision_role` to distinguish rejection risk from technical severity:

- `potentially_dispositive`: could justify rejection if unresolved;
- `posture_material`: could change the recommendation independently or cumulatively;
- `revision_value`: a verified improvement that does not determine the posture;
- `polish`: writing, presentation, metadata, or optional refinement.

Use `repairability` to state the smallest credible route: current-design repair, claim narrowing, additional analysis, new evidence, redesign, unclear, or no clear fix. The legacy `essential` field mirrors `potentially_dispositive` only for compatibility with shared counts and older tooling.

Contract v0.4 also requires canonical `paper_position`; stable evidence IDs and representations; `evidence_boundary`; `minimum_repair`; one `display_evidence_id`; explicit related evidence/locations; and, in a current full review, one or more `candidate_ids` joining the finding to every admitted, weakened, or merged discovery row that it resolves. `related_locations` is the complete occurrence inventory for that defect concept, including locations consolidated into one finding; its aggregate count must reconcile to `run.json.finding_granularity`. Every evidence item resolves to a source anchor, checked scope, computation, or external-source record as its representation requires. Paper order comes from the source manifest, never lexical section labels.

## `synthesis.json` — v0.3/v0.4 referee synthesis

Validate against `assets/synthesis.schema.json`. Record the overall assessment, specific strengths, review posture, posture rationale, upgrade conditions, convincingness, companion writing count, and principal concerns. When both target venue and tier are unspecified, use `not_assessed` for the publication posture. The reports then open with a technical verdict built from the principal concerns (their `decision_effect` and `repairability`), so set those two fields with care, and use `posture_rationale` to explain that verdict in terms of the paper instead of repeating it or explaining the missing venue. Accept is refused while a critical or major finding is open. Reject is refused without a principal concern, unless the `posture_rationale` mapping cites, beside a claim, a critical or major comment that the author set aside; the report then names that comment as the ground. A principal concern may group several findings with one root cause or several findings that jointly determine the posture. Every potentially dispositive finding must appear in a principal concern. Do not create a new concern during synthesis; all linked findings must already be active, verification-passed, and routed to substance. In v0.4, `support_mappings` must cover every overall-assessment, strength, posture, upgrade, principal-concern, and convincingness statement with resolving claim, finding, and/or evidence IDs. Current strict full reviews resolve claim IDs only from anchored canonical claim families, never from a finding's self-declared links. Finding and evidence support is eligible only while the owning finding remains active and verification-passed; every evidence ID must name its reciprocal finding owner in the same mapping. A clean strength uses one or more precisely anchored canonical claims without adverse finding evidence. Each principal-concern rationale and upgrade mapping uses exactly that concern's linked active, verification-passed findings. These rules keep a dismissed concern, failed verification, or orphaned quotation from silently supporting the referee synthesis.

## `report.md` — v0.3/v0.4 substance report

Immediately below the H1 title, add one compact `Review files` line linking `README.md`, `report.md`, `editing-comments.md` when present, and `fix-plan.md`. Do not link an audit trail. Rewrite these links when projecting the renamed copies under `review/reports/` so every reader link remains valid.

Use this structure:

```markdown
# Referee Report

[Only in a quick review, generated: a line that says that it looks for the main problems and, if so, that it did not check the writing.]

## Overall assessment
[A cohesive referee narrative: question, design/model, evidence, main answer, verified contribution, specific strengths, and bottom-line credibility judgment.]

## Recommendation and main grounds
[Only when the recommendation is Not assessed, generated: whether the main claim is supported, and whether the paper must narrow its claim, needs new analysis or a new solution, or both.]

**Recommendation**: [Reject / Weak R&R / Strong R&R / Accept / Not assessed, because no target journal was named]

[Explain why the assessment follows, what is repairable, and what observable revision would change it.]

## Issues that could prevent publication
[Generated: one line that says which issues can be met by a narrower claim, can be corrected, or need new analysis, new evidence, or another design. Where a narrower claim has to wait for other comments on the same issue, it names them.]

### 1. [Principal concern title]
<!-- principal_concern_id: PC-01 -->
<!-- linked_finding_ids: LOGIC-01 -->
[State the claim, evidence delivered, exact gap, and decision consequence. The generator closes with the upgrade condition, so write it as an instruction to the author, and "See Comments 1, 2 and 9." Keep stable links in hidden metadata.]

## Other major issues
- **Comment 7:** [title].

[Generated: first every posture-material finding not already grouped above, then every other critical or major comment, so the opening reaches all of them.]
<!-- linked_finding_ids: LOGIC-02, EMP-01 -->

## Is the argument convincing?
[State which links in the central claim-evidence-warrant chain are convincing, which remain provisional, and the smallest concrete changes that would make the argument persuasive.]

## Closest literature and key differences
[Include only when verified public comparators materially affect contribution framing. State the bottom-line contribution judgment; explain what each distinct prior work does, the meaningful difference, whether the manuscript's claim is convincing, and the minimum fair reframing. Mention each intellectual work once even when it bears on several claims or has several versions. The generator prints every supported comparison whose screening asks for a citation or a direct comparison, whatever its `materiality`, and says after the result when only the abstract could be read. It also names here any checked study that contradicts a claim and any work that could not be read.]

## Detailed Comments (N)

### 1. Section 3.1: [short issue title]

**Issue**: [One-sentence diagnosis matching the canonical ledger issue.]

**Relevant text**:
[Use a block quote for manuscript text. Use an unquoted note for reviewer observations, comparisons, computations, or checked absences.]

**Concern**: [Explain the missing logical or evidentiary step and which claim or interpretation is affected. Make the reasoning self-contained.]

**Suggestions**: [Give the minimum concrete repair, explain why it resolves the concern, and add one decisive check only if the broader claim is retained.]

**Status**: [Pending]

## Other works cited
[Generated: one full reference with its link for each work that a comment uses as evidence and the literature section does not name.]
```

The literature section is optional, but its position is fixed when present: after `Is the argument convincing?` and immediately before `Detailed Comments`. Project it from canonical work families, claim assessments, literature comparisons, and candidate screenings. Preserve claim-specific comparison rows internally while deduplicating the author-facing discussion by intellectual work. `fair_restatement` must be substitute-ready manuscript language, while `recommended_change` carries the editing instruction and is printed under the study it concerns. The citation prints the year of the version whose venue and identifiers are recorded (`publication_date`), not the year of its first draft. Use complete referee prose; do not expose source IDs or audit labels, repeat a source by claim, or assemble fragments with stock clauses.

Render `Relevant text` from the finding's designated display evidence. Render `verbatim` records and normalized source transcriptions as quotations. Render reviewer observations, comparisons, computations, and checked absences as unquoted evidence notes, without internal bracket labels such as `[Reviewer observation]`. Canonical `representation` metadata—not a prose prefix—preserves provenance. A composite comparison must cite at least two source anchors and verify every cited component. Never make reviewer prose, a composite comparison, an omission, or a computed result look like manuscript text. Multi-location findings list the related checked anchors in `Concern`. When evidence declares `locator.page`, that page must agree with every referenced source anchor; leave it null for cross-page composites until the contract defines explicit anchor roles. Legacy canonical content may retain a matching prefix, but deterministic report generation removes it.

Keep canonical provenance and author-facing location labels separate. Source-manifest and writing-occurrence `locator` values retain the exact source locator needed for reconciliation, including ingestion geometry and stable IDs when present. Reports, PDF output, and Review Desk must never display bounding boxes, source IDs, anchor IDs, block IDs, hashes, extraction methods, or audit key-value syntax. Use a readable section, exhibit, paragraph, equation, or page label. A PDF ingestion locator may reduce deterministically to `PDF p. N`; if no safe label can be derived, supply the writing occurrence's `reader_locator` and fail completion when it is absent or itself exposes provenance. Hidden canonical metadata remains available to validators and later review rounds.

Set `N` to the actual number of surviving substance-channel comments, normally `0..100` under the current full contract. Do not pad toward the capacity, stop discovery when it is reached, or truncate active findings. If more than 100 independently defensible substance findings remain after true-root consolidation, pause completion for explicit user resolution. Sort by `importance_rank`, not manuscript order. The rank is globally severity-first: all critical findings precede all major findings, all major precede all minor findings, and informational observations come last; decision role and repair payoff order findings only within a severity tier. Number comments consecutively and use the visible format exactly:

```markdown
### {number}. {location}: {short issue title}

**Issue**: {canonical issue}

**Relevant text**:
{quoted source excerpt or unquoted evidence note}

**Concern**: {missing step and paper-specific consequence, then the effect on the reader}

**Suggestions**: {minimum concrete repair and any necessary decisive check}

**Status**: [Pending]
```

The generator builds `{location}` from the section, exhibit, and page of the displayed evidence. A missing section comes from the anchor or its coverage unit. The generator leaves out an exhibit, numbered section, abstract, introduction, or conclusion that the title already names ("Table 1 reports a mean above the maximum"), unless only a page would be left.

Use the field meanings in [comment-style.md](comment-style.md). `Concern` diagnoses without repeating `Issue`; `Suggestions` starts with the minimum defensible repair and omits recommendation signposting. Keep `fix.what`, `fix.how`, and the full resolution condition distinct in `findings.json`. For critical and major findings, state the paper-specific consequence. `evidence_boundary` stays in the ledger: the generator adds it to the `Concern` of a critical or major substance comment only, and leaves out a closing contrast ("the paper establishes X; it does not establish Y") whose second half the comment already states. For an inherent data limit, say explicitly that the concern is claim scope rather than the data constraint and lead with a no-new-data repair.

Apply the clarity register in [comment-style.md](comment-style.md). Each comment must stand on its own and walk the author through the full chain from evidence to concern to repair. Open with the concrete problem, gloss reviewer-introduced non-obvious acronyms and load-bearing specialist terms, explain what a named diagnostic checks, identify the paper-specific conclusion or object at risk, and explain why the suggested change is sufficient. Use natural, collegial prose; remove machine-like audit narration and compressed shorthand. Merge overlapping repair prose rather than concatenating it. These are semantic requirements; automated lints intentionally cover only high-confidence surface failures.

Do not use repeated courtroom or competitor-style boilerplate such as `As written`, `the strongest author-side defense`, `supports that defense only to this extent`, `a proportionate repair`, `there seems to be an issue`, or `the document would benefit from`. Do not mechanically lowercase titles into prose. Preserve acronyms, proper names, exhibit labels, and mathematical notation. Titles must describe the observed object and consequence; reserve `invalid`, `incorrect`, `severe`, `fatal`, and similar labels for formally established errors.

Use `[Pending]` for open or challenged findings and place it as the final visible field. The active detailed-comment inventory excludes resolved, dismissed, and refuted candidates.

Place a machine-readable ledger link in a hidden Markdown comment immediately below each heading, for example `<!-- finding_id: LOGIC-01 -->`, so the visible format remains unchanged.

For an omission, quote the nearest statement that creates the disclosure burden, and record the search in the finding's `absence_probe` ([verification-protocol.md](verification-protocol.md), section 2). The report prints the `content` of the absence row, without quotation marks, below the quote under `Relevant text`: write it as one plain sentence that says what the paper leaves out. The scope and the terms go to `evidence/verification.md` and never into a report. Do not invent a quote saying the paper omits something. For a table, figure, equation, or code finding, render the exact typed evidence in the block quote and name the exhibit or file in the heading.

For claim-consistency or overclaim findings, link all material occurrences in the ledger even when the visible quote shows only one representative sentence. Name the conflicting or qualifier-dropping locations in `Concern`.

Keep the synthesis prioritized even when the detailed-comment section is long. It will normally contain only a few root-cause essentials; preserve every independently or cumulatively dispositive concern. Give each comment the length that [comment-style.md](comment-style.md) describes; the number of comments is no reason to shorten one. Put writing mechanics, venue analysis, scope, and verification logs in their designated companion or evidence files, not in the substance report.

## `editing-comments.md` — v0.3/v0.4 companion report

Full mode requires this separate report. Quick mode creates it only when writing-channel findings exist or the user requests writing analysis; without `evidence/writing.json`, finalization writes a short standard opening and the comments. Journal fit is an opt-in addendum.

```markdown
# Editing comments

## Editing assessment
[Reader-facing diagnosis, specific strengths, and overall revision priority.]

## Highest-return editing revisions
[Three to five concise, ranked actions linked, where useful, by visible comment number.]

## Section-by-section reader audit
[For each relevant section: current job, what works, reader friction, revision direction, and visible related-comment references where useful. Adapt the lens to the paper type.]

## Terminology, definitions, and notation
[Canonical terms, treatment/group labels, units, horizons, abbreviations, variables, and cross-reference style. The table lists only the entries that need a change; one sentence names the consistent ones.]

## Tables and figures as writing
[Caption self-containment, titles, units, continuation headings, accessibility, and layout. Route scientifically misleading exhibit content to the substance report.]

## Mechanics and copyedit inventory
[Exact corrections grouped by kind, with a readable section, exhibit, paragraph, equation, or page location. A kind without a correction is left out, and a kind that could not be checked says so. A correction that has its own comment points to it instead of explaining it twice. Write `notes` as advice to the author; how you checked a passage belongs in `render_verification`. Preserve exact source locators, bounding boxes, IDs, and render checks in canonical evidence rather than exposing audit syntax.]

## Style and writing improvements
[Concrete optional or recommended revisions plus the redundancy map. Distinguish objective corrections from matters of style.]

## Detailed Editing Comments (N)

### 1. Section 3.1: [short writing issue title]
<!-- finding_id: WRT-01 -->

**Issue**: [Exact writing, consistency, or presentation problem.]

**Relevant text**:
> [Exact manuscript evidence]

**Concern**: [Why the expression is incorrect, inconsistent, or difficult to read.]

**Suggestions**: [The exact replacement or bounded edit sequence.]

**Status**: [Pending]
```

Set `N` to the active editing-channel count, normally `0..30` under the current full contract. The canonical `report_channel` value remains `writing`; this is an internal compatibility field, not the report's reader-facing name. Use the same hidden finding link and issue-first, status-last contract as `report.md`. Editing comments are normally compact. Both reports preserve global `importance_rank`; visible numbering is consecutive within each report. The 30-comment capacity is neither a target nor a discovery limit; if true-root consolidation leaves more than 30 verified editing findings, pause completion rather than omit them. Current full packages use writing-audit schema v0.4 and generate the seven core sections above entirely from `evidence/writing.json`; hand-edited or stale preambles fail synchronization.

Add `## Journal fit and submission strategy` only when `run.json.requested_addons` contains `journal_fit`. When the add-on is absent, record `venue_fit.status: not_requested` and emit no placeholder section or dated/candidate/finding payload. When requested and current literature access exists, give 3–6 candidate journals. For each, cite dated official scope evidence, verify 1–2 recent comparator papers with HTTPS links and access dates, state the evidence standard currently met versus still needed, and include verifiable format constraints when relevant. Evidence dates cannot be later than the venue assessment date or current date. Give an ambitious-to-safe sequence and revision-contingent fit. Use qualitative tiers only and never invent acceptance probabilities. If search is unavailable, mark the requested assessment `bounded`.

Do not put an `Assessment Boundary` section in either author-facing report. The landing page may include concise `What was reviewed` and, only when relevant, `What could not be checked` sections. Keep matrices and technical scope state under `supporting/`.

The split is presentational, not a loss of coverage. `fix-plan.md`, counts, coverage, and evidence artifacts continue to cover all active findings across both channels exactly once.

## `fix-plan.md`

Start with: “Objective: improve the paper for [venue/tier or intended audience] by resolving the verified concerns below.”

Use:

- **P0 — essential before submission:** every critical and every other essential issue, with all critical items first and then dependency ordered without crossing the severity boundary.
- **P1 — substantive revision:** every other comment with the role `posture_material` or `revision_value`, minor ones included, in order of importance.
- **P2 — copyediting and optional polish:** every comment with the role `polish`.

Include every active detailed comment exactly once in P0, P1, or P2. No critical finding may depend on a lower-severity finding that would have to precede it; merge the shared root cause or raise the prerequisite, and never leave the dependency out. A long exhaustive review may therefore have a long fix plan. These are reviewer repair tiers. The author's separate P0/P1/P2 choices in Review Desk remain personal implementation priorities and never rewrite severity or `importance_rank`.

Render the author action as a Markdown task checkbox while retaining a stable finding-ID heading for reconciliation. At the top, say in which order to work through the priority levels that occur, and that a later review compares each revision with its **Done when** condition. Keep Review Desk controls, disposition vocabulary, export filenames, and agent-handoff instructions in the reader landing page and viewer rather than repeating them in the revision plan or PDF. User priority is a planning override and never changes referee severity.

The plan keeps this order strictly. It and the opening of `report.md` name the critical and major comments to settle before a number or a claim is reworded: those whose repair can change the results, those that correct an error behind a principal concern, and those that another critical or major comment depends on. A comment on the contribution counts only if it needs new work or if another critical or major comment depends on it. So record each real prerequisite in `fix.dependencies`. The plan gives the main repair and leaves the evidence, the reasons, and the further steps to the comment with the same number; its introduction says so once. A line without a value is left out.

For each item include:

- finding ID;
- `Where`: the displayed location and every readable entry of `related_locations`;
- `Action`: `minimum_repair`. The comment prints `minimum_repair` and then `fix.how`, so a reference in `fix.how` such as "the first option" must point into `minimum_repair`. `fix.what` is printed only when `minimum_repair` is empty, so it must not hold an instruction that the other two lack;
- `Replace`: the exact wording from `fix.patch`, unless the action or the copyedit inventory already gives it. Keep `fix.patch` null, or leave a marked slot, when the right wording depends on a result that is not known yet;
- `Narrower claim`: `fix.claim_narrowing_alternative`, only where narrowing the claim is the repair (`fix.strategy` is `narrow_claim` or `repairability` is `claim_narrowing`) and the item has no `Replace` line and does not say it in `Action` already;
- prerequisite items, following the computation: a repair that reports results of a new solution, estimate, or sample depends on the item that changes it. A number copied wrongly, such as 34 for 3.4, has no prerequisite, even if later analysis may change it again; say so in `fix.how`;
- estimated effort (`minutes`, `hours`, `days`, `weeks`, `new-data`, or `not-estimable`);
- decisive completion evidence;
- objection preempted and publishability payoff;
- `Feasibility`, only when the present design cannot support the full repair.

Render `Done when` from the finding's own `fix.resolved_when` and `Payoff` from `fix.publishability`. Reject migration boilerplate such as `ID closes when...`, `The revised paper implements this repair...`, or `Closing ID removes the submission risk...`; do not reconstruct either field from the action, issue, or severity at presentation time.

Do not convert an unfixable issue into a long task list. State the portfolio choice: redesign, narrow the claim, collect new evidence, or retarget.

## Evidence files

- `evidence/candidates.json`: current full-review discovery ledger. It records every independent pass, its exact source-unit and active-burden scope, and every provisional candidate with a final `admitted`, `weakened`, `refuted`, `merged`, or `bounded` disposition, or `user_excluded` for a comment that the author set aside before a later round. Retained rows map bidirectionally to active findings; merged rows name one non-merged target; rejected or bounded rows retain a concrete reason. Discovery passes collectively cover every in-scope unit and active burden. Fewer than 30 substantive survivors trigger one complete `low_count_recovery` pass without creating a quota. Saturation passes join exactly to `coverage.json.second_sweep.rounds`, and the final complete pass revisits the whole in-scope review boundary while adding zero retained findings.
- `evidence/source-manifest.json`: v0.4 source hashes, normalized extractions, stable anchors, and source-derived paper order. Manuscript, appendix, supplement, supplied bibliography, supplied-code, and supplied-data-dictionary rows are internal sources and join exactly to `run.json.assessment_boundary`; external literature records stay outside that boundary in `external-sources.json`. A separate `.bib` or reference file uses the `bibliography` role so citation keys and records can be anchored without treating that file as manuscript prose.
- `evidence/verification.json`: v0.4 finding-by-evidence verification records; every pass resolves to an anchor, computation, external source, or checked-absence scope.
- `evidence/computations.json`: v0.4 reproducible numerical/algebraic checks with input anchors, tool/method, tolerance, result artifact, and hash. Legacy computation schema v0.1 requires reciprocal finding links. Schema v0.2 also permits a clean audit-only computation when its `audit_links` match exactly the analytical entry or magnitude assessment that canonically cites it; orphan and one-way links fail validation.
- `evidence/external-sources.json`: new or re-finalized full reviews use schema v0.4. Every material literature-facing manuscript claim maps to internal claim IDs and exact anchors, query families, claim-level coverage, a source-supported assessment, and a fair restatement. Structured source records preserve ordered authors, authoritative metadata, earliest public date, work family, correction or retraction status, and lawful capture policy. Candidate screening records every retained plausible result, including excluded and version-duplicate works, with citation status, temporal relation to the manuscript cutoff, materiality, disposition, proportionate action, and an exact insertion anchor and proposed positioning change when a citation is warranted. A source may support several claim-specific comparison rows; no main-result field or one-source-one-row rule is imposed.

  `complete` requires every inventoried claim to have completed claim-appropriate multi-route coverage, every retained result to have a screening decision, resolved or explicitly non-applicable citation chaining, completed current-frontier coverage through working papers, recent publications, or field syntheses as appropriate, no unresolved material candidate, and two final reasonable expansion rounds yielding no new material work. It imposes no candidate, comparator, journal, or paper-count quota. `bounded` and `not_assessed` retain structured reasons and completion conditions. Exact proposition-support records remain tied to saved UTF-8 spans and hashes; canonical metadata projections bind ordered authors, identifiers, dates, version chronology, and record status but cannot support substantive results, and partial or conflicting support carries an assessment note. Legacy schemas v0.3, v0.2, and v0.1 remain readable under their original guarantees.
- `evidence/reconstruction.md`: claim inventory, derivation ledger, methods map, digest.
- `evidence/reader-claim-audit.md`: reader map, cross-section claim ledger, economic argument and evidence audit, convincingness assessment, data-limitation classifications, and report-tone check.
- `evidence/claims.json`: schema-valid audit scope, claim families, canonical supported claims, occurrence comparisons, reader map, comprehensive terminology/variable definitions, structured central-argument assessment, and structured writing audit. New or re-finalized full reviews use claims-audit schema v0.2 and also record economic links, full comparison or intervention content, cross-result relationships, evidence-object completeness, magnitude context, and population/domain transport under `argument_audit`; legacy v0.1 claims audits remain validator-compatible under older contracts and immutable v0.4 receipt-schema-v0.1 packages. Every current claim family classifies `literature_facing`; a false value carries a short exclusion basis, while every true claim must join to the external literature ledger in a complete or bounded frontier. Its coverage-unit list must match the manuscript coverage inventory. In the current strict full contract, every claim occurrence binds exact or normalized text and its locator to one precise source anchor, and a claim family's anchors equal the union of its occurrence anchors. Reader rows identify their claim families and resolve back to those anchors; clean reader states also cite a source-wide scope anchor as `checked_absence`. Term rows bind first use to a precise anchor, cite direct support, and use scope-anchored absence for clean or undefined states. Only active, passed finding evidence can satisfy a reciprocal row-to-finding join. Computations and external **support records** may supplement source support but cannot replace the manuscript anchor for a manuscript claim. The `terminology_inventory` adjudicates every PDF-ingestion symbol candidate except operators, accents and digits, and every economic term added to it, as `mapped_term`, `standard_unambiguous_notation`, `prose_noise`, `extraction_artifact`, or `non_load_bearing`, with a reason and exact occurrence anchors; non-PDF manuscript sources declare a candidate inventory or a bounded manual scope. Mapped load-bearing terms record first-use and definition anchors, or a scope-anchored definition absence when genuinely undefined. Every unsafe claim occurrence, inconsistent or unresolved reader state, undefined, inconsistent, or overloaded load-bearing term, and adverse v0.2 argument-audit state must map to an active verified finding or a structured bounded state permitted by the schema. Row-level bounded states propagate to collection and coverage status, and a bounded headline argument propagates to the central assessment. A quick review needs this file only when a burden trigger, or a synthesis mapping without a finding, cites a claim ID.
- `evidence/figures.md`: readable per-figure inventory, visual findings, checked-clean results, and caption/text reconciliation.
- `evidence/figures.json`: schema-valid separate rendered-figure audit. New or materially refreshed audits use v0.2 rows that bind each figure to both its source-manifest row and coverage unit, plus hashed full-page and optional crop assets, visible identity evidence, pages, visual checks, correspondence status, and finding mappings. Any bounded visual, caption, correspondence, or identity state requires a structured `assessment_boundary`; an entirely unbounded row sets it to `null`. This invariant applies in quick and full mode. For PDF sources, the asset path, digest, and page must join exactly to the authenticated PDF-ingestion page-render or figure-crop record; legacy v0.1 rows remain valid. A figure-free paper must explicitly confirm that the rendered manuscript contains no figures.
- `evidence/tables.md`: readable per-table rendered audit, extraction conflicts, table-contract results, checked-clean states, and text/claim reconciliation.
- `evidence/tables.json`: schema-valid separate rendered-table audit. New or materially refreshed populated inventories use schema v0.2, with structured source bindings and immutable, role-declared render assets joined to canonical PDF-ingestion pages and table objects where applicable. Any bounded render, extraction, visual, correspondence, check, or identity state requires a structured `assessment_boundary`; an entirely unbounded row sets it to `null`. This invariant applies in quick and full mode. Version 0.1 remains readable only for backward compatibility. Every table coverage unit must map exactly once; extraction/render conflicts must be resolved from the rendered page or bounded. A table-free paper must explicitly confirm that the rendered manuscript contains no tables.
- `evidence/analytical-audit.md`: readable partition/regime, measure-algebra, assumption-implementation, derived-number, comparison-harmonization, timing/test, and availability/exclusivity ledgers.
- `evidence/analytical-audit.json`: schema-valid analytical ledgers covering all seven domains, with every adverse state mapped to an active finding and every bounded or inapplicable domain explained. New or re-finalized full reviews use analytical-audit schema v0.2. Every typed locator has a `record_ref` that appears directly in the entry's evidence references and reconciles the locator's source, locator, and representation-appropriate content to one canonical anchor, finding-evidence, computation, or external-source record. A bounded v0.2 entry or check propagates to the domain and reciprocal coverage dimension. Legacy v0.1 ledgers remain validator-compatible under older contracts and immutable v0.4 receipt-schema-v0.1 packages, and must still contain substantive source-specific evidence.
- `evidence/writing.md`: readable language-mechanics, consistency, style, and optional venue audit. Routine bibliography and citation-accuracy checking is outside the default editing comments; load-bearing source support stays substantive.
- `evidence/writing.json`: schema-valid assessment, terminology and exhibit summaries; section and redundancy audits; mechanics corrections; consistency groups; style suggestions; and optional dated evidence-backed venue candidates. Current source-derived rows cite canonical evidence and coverage units: issue occurrences bind exact or normalized text to anchors, while checked-clean mechanics and consistent terminology use scope anchors with `checked_absence`. Only active, passed finding evidence can support an adverse row. Citation accuracy and source-support verification stay in the substantive source audit, not this writing artifact. Review-contract and writing-audit versions are independent; current full runs use writing schema v0.4, which has no `reference_audit`, while legacy packages retain their declared versions.
- `evidence/coverage.md` (generated): rendering of source units, source-inventory closure, the activated-burden audit, applicable audit dimensions, saturation rounds, and bounded areas.
- `evidence/coverage.json`: schema-valid source/anchor-bound units, an exact audit row for every activated burden, extensible descriptive lens tags, applicable structured dimensions, finding mappings, and saturation-loop state. `second_sweep.rounds` retains every complete sweep, its candidate pass, coverage units, and new retained findings; `saturation_reached` is true only when the final round covers every non-excluded unit and active burden and adds none. The three `second_sweep` counts cover only the candidates that the saturation passes raised. Current full reviews also partition every syntax-derived Markdown/LaTeX heading or environment and every authenticated PDF page, block, table, figure, and equation in `source_inventory`; covered objects map to source-bound units and covered PDF tables/figures map reciprocally to rendered-audit rows. Duplicate, false-positive, bounded, and non-substantive outline exclusions are explicit object decisions, never silent omissions. A source-wide scope anchor can support checked absence but cannot certify granular coverage. Every internal source and anchor is covered; a code-range anchor requires a typed code unit. Supplied code, a supplied data dictionary, or a supplied-code capability state (`not_permitted`, `static_only`, or `executed`) activates a reproducibility or computational-validity burden whose audit covers all units derived from those materials. This exhaustive artifact is full-mode only; quick mode records the trigger and active burden without claiming full unit coverage. Family and branch tags are routing metadata only; activated burdens control scope.
- `evidence/sources.md` (generated): rendering of the external-source ledger, including actual queries, verified records, supported propositions, access dates, closest-paper comparisons, and structured boundaries.
- `evidence/verification.md` (generated): pass/fail matrix from `evidence/verification.json`, and the search behind each finding of an omission.
- `finalization.json`: v0.4 receipt listing the exact version/mode/source gate set and hashes of every finalized canonical/generated artifact, including `paper-review.pdf`. It is produced only by the fail-closed finalizer, after per-file atomic replacement and ordinary-failure rollback; it does not assert filesystem-wide multi-file atomicity. Current full receipts use schema v0.3 and include `structured_audit_v02` plus `burden_coverage_v02`; current quick receipts use schema v0.2 and include neither. Immutable schema-v0.1 and schema-v0.2 receipts retain only their original guarantees.

Any claimed numerical mismatch must link to an auditable recomputation input/output (use `scripts/stat_recompute.py` for its supported identities) and the exact manuscript locator. Hand arithmetic is not verification, and an `unresolved` result is not a mismatch. Conditional inference findings must record which reconstructed fact activated the check; absence of an irrelevant conventional diagnostic is not a finding.

## Ship gate

For contract v0.4, invoke the resolved skill Python interpreter with `"$SKILL_ROOT/scripts/finalize_review.py" review/supporting` as the only completion path, using native shell syntax on macOS, Windows, or Linux. Run `finalize_review.py --preflight review/supporting` first. It works on a temporary copy, leaves the package unchanged, and lists the problems it finds at once: ledger errors first, then text that a report cannot carry. The PDF layout is checked last, so a problem there, such as a line that is too wide, can show only when everything else is right. A line that starts with `note:` points to wording that repeats itself, two different texts for one passage, a character that the PDF cannot show, or a judgment to check again, and never stops finalization. It does not ask for files that finalization writes itself (`report.md`, `README.md`, `fix-plan.md`, `editing-comments.md`, `review-manifest.json`, `evidence/sources.md`, `evidence/verification.md`, `evidence/coverage.md`, `evidence/round-reconciliation.md`), so never write those by hand. `validate_review.py --strict-complete review/supporting` is for a finished package, because it also expects those files. Finalization sets `status`, `stage_status.delivery`, and, once the verification stage and every active finding have passed, `verification_passed`. Finalization runs the same preflight first, including mode history, occurrence counts, provenance, LF-only UTF-8 canonical text, source trust, and all semantic completion conditions. Only then does it stage a completed run plus generated reports, plan, and PDF; verify source integrity, structured evidence, channel capacities, and deterministic PDF synchronization; reject unsafe paths; validate the staged package; replace each generated artifact atomically; attempt rollback on ordinary failures; and write the hashed finalization receipt last so an interruption cannot leave a receipt-valid partial package. When `run.json.prior_round` is active, it validates the reconciliation JSON and rewrites its Markdown projection before generating the report manifest and PDF, so neither can embed stale round state. When the canonical directory is named `supporting`, it then refreshes the clean parent delivery. Use `--check` and the individual generators or validator to diagnose failures, not to bypass the transaction.

Contract v0.3 uses `generate_reports.py --check`, `generate_fix_plan.py --check`, and `validate_review.py`; v0.1/v0.2 use only gates applicable to their archived layouts. Fix every error and do not deliver a nonpassing package as final. Archived v0.3 reports remain structurally valid, but current deterministic generation requires `Issue`, `Relevant text`, `Concern`, `Suggestions`, and `Status`.
