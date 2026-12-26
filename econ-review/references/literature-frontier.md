# Literature and Contribution Verification

## Contents

- [Operating state](#operating-state)
- [1. Inventory the claims](#1-inventory-the-claims)
- [2. Search through complementary routes](#2-search-through-complementary-routes)
- [3. Screen candidates and resolve versions](#3-screen-candidates-and-resolve-versions)
- [4. Verify sources and author attributions](#4-verify-sources-and-author-attributions)
  - [Capture exact support safely](#capture-exact-support-safely)
- [5. Compare contributions fairly](#5-compare-contributions-fairly)
- [6. Decide whether a missing paper matters](#6-decide-whether-a-missing-paper-matters)
- [7. Stop only at documented closure](#7-stop-only-at-documented-closure)
- [8. Write constructive findings](#8-write-constructive-findings)

In a full review, literature and contribution verification is a core stage whenever a confidentiality-safe search is authorized. It covers the manuscript's material novelty, contribution, priority, attribution, and load-bearing citation claims. If permission, search systems, or source access prevents that work, mark the affected claim `bounded`; do not replace live evidence with model memory. A quick review may narrow the claim set to the central contribution, but it must state that boundary.

When literature is in scope, a quick review does at least this: check the papers that the manuscript itself calls closest; run one search by concept or economic object and one for recent work; and open the two or three closest studies, plus any hit that may report a null or opposite result. It then records `bounded` for `frontier_audit`, `search_closure`, and each row of `claim_search_coverage`, with a `boundary` (`reason`, such as `outside_assessment_scope`; `affected_scope`; `impact`; `completion_condition`) that says what a full search would add.

Before any outbound query, record `search_confidentiality` as `forbidden`, `deidentified`, or `exact_allowed`. Default confidential or unpublished manuscripts to `deidentified`. Exact titles, distinctive phrases, author identities, manuscript identifiers, and unpublished numerical fingerprints require `exact_allowed` permission. Log the literal outbound query, date, system, disclosure class, and retained result IDs. Under `forbidden`, execute no query. When deidentification makes a necessary search uninformative, bound the judgment rather than disclose the manuscript.

## Operating state

Current full reviews record the frontier in `external-sources.json` schema v0.4 as:

- `complete`: every material claim is mapped to adequate search routes; every plausibly close result has been screened; work versions and chronology are resolved as far as the evidence permits; load-bearing comparisons and attributions are source-verified; and the stopping rule below is satisfied;
- `bounded`: search was attempted or required, but permission, systems, metadata, chronology, or source access prevents a defensible conclusion; or
- `not_assessed`: literature verification was outside the authorized scope and no search was attempted.

Both `bounded` and `not_assessed` require a structured boundary naming the affected claims, the consequence for the review, and what would complete the check. Use `bounded`, not `not_assessed`, after a partial search. There is no required paper count: one verified antecedent may defeat an absolute priority claim, while a broad contribution may require many screened candidates. A source list without claim coverage, screening decisions, and search closure is not a complete frontier.

The v0.4 join is compact but explicit:

- `claim_assessments` links each literature-facing statement to `internal_claim_ids`, exact `manuscript_anchor_ids`, query families, sources under assessment when applicable, an assessment, its reason, a fair restatement, and finding links;
- `query_families` and `claim_search_coverage` record discovery routes and reciprocal claim coverage;
- `candidate_screening` records every retained plausible result, including exclusion and version-duplicate decisions, plus any exact insertion anchor and positioning change;
- `work_families` resolves intellectual works across versions and preserves the earliest public date;
- `literature_comparisons` permits several claim-specific, dimension-specific comparisons to the same source; and
- `search_closure` records screened and unresolved candidates, citation chaining, current-frontier coverage, the final expansion rounds, and the stopping basis.

Each external source has one stable `EXT-*` ID. Exact proposition-support records attach substantive statements to a saved UTF-8 support span, access scope, and span hash. A matching span proves what was captured, not that an arbitrary interpretation follows from it. Dates must be chronologically possible, and the assessment date must be updated when the query or source ledger changes.

Every internal claim family explicitly records `literature_facing`. Mark it true for every material contribution, novelty, priority, attribution, coverage, citation-support, contradiction, or replication statement, whether or not it is a headline claim. A false value requires a short exclusion basis. A complete or bounded frontier must map every true claim, a complete one also maps every headline claim, and each literature assessment must cite an exact anchor belonging to every internal claim it maps.

## 1. Inventory the claims

Anchor every material literature-facing statement before searching, including:

- priority or superlative claims such as “first,” “novel,” “only,” “unexplored,” or “most comprehensive”;
- statements of the gap, closest literature, and incremental contribution;
- claims that another author establishes, assumes, measures, omits, contradicts, or leaves unresolved;
- claims about accepted methods, standard findings, replication, contradiction, or the state of evidence; and
- citations carrying a premise, mechanism, calibration, identification choice, or interpretation needed by the paper's own argument.

For each claim, record its manuscript anchor, exact scope and qualifiers, claim type, contribution dimensions, search routes, candidate sources, verdict, fair restatement, and any resulting finding. Do not collapse several distinct “first” or attribution claims into one generic novelty judgment.

Use a common comparison spine that works across designs:

- economic question and object;
- mechanism, model restriction, or causal/descriptive channel;
- evidence object: data, variation, experiment, theorem, model, measurement, calibration, or prediction task;
- main result, sign, magnitude, welfare or equilibrium implication, and uncertainty where relevant;
- population, market, institution, geography, and period;
- decision, policy, or scientific relevance.

Add only claim-specific dimensions activated by the paper: estimand and identifying variation for causal work; measurement target and validation for descriptive work; assumptions, equilibrium concept, proposition, and proof domain for theory; moments, identification, fit, counterfactual, and solution method for structural work; dynamics, aggregation, policy rule, and transition path for macro work; target, loss function, split, benchmark, calibration, and transportability for prediction or machine learning; and all applicable dimensions for mixed papers. These are comparison prompts, not fixed checklists.

## 2. Search through complementary routes

Build a claim-to-search matrix and use several routes that fail differently:

1. The manuscript's bibliography and the papers it presents as closest.
2. Concept, question, mechanism, result, and economic-object searches using synonyms and field vocabulary.
3. Design, model, estimand, data, institutional setting, or policy-instrument searches activated by the claim.
4. Surveys, handbook chapters, review articles, and recent field overviews as maps to terminology and foundational work, not as substitutes for primary sources.
5. Backward references and forward citations from the closest verified candidates.
6. Recent journal and working-paper searches appropriate to the field's publication lag.
7. Author, title, phrase, and version searches for chronology or duplicate checks only when the outbound policy permits them.

After the claim inventory is stable, batch overlapping claims into shared query families and run independent metadata, repository, citation-chain, and primary-source retrieval routes concurrently when access permits. Reuse a verified work-family record across claims, but keep claim-specific screening, overlap, and disposition rows. Parallel retrieval reduces waiting time; it does not replace the two zero-yield expansion rounds or permit a discovery index to stand in for the primary source.

For each central claim, name the foundational works that define the question as well as the recent papers closest to it. A field editor expects both: a paper on fiscal and monetary interaction that is compared only with last year's working papers is not well placed. Search older foundations and the current frontier; do not impose a mechanical date window, journal list, or database quota. For active policies or institutions, distinguish stated or survey outcomes from realized administrative, market, or behavioral outcomes. The latter may change positioning or suggest validation, but does not automatically invalidate a paper about beliefs, communication, measurement, or another mechanism.

For broad contribution, novelty, priority, coverage, contradiction, or replication claims, complete coverage includes the manuscript bibliography, a concept or economic-object route, a mechanism/model/design/evidence route, and a current-frontier route through recent working papers, publications, books, or field syntheses as appropriate. For a named attribution or citation-support claim, complete coverage includes the manuscript bibliography and an author/version route. These are claim-level search burdens, not empirical or theoretical design checklists.

File each query family under the route it really followed, because closure checks the route. `recent_frontier_coverage` accepts only query logs from families whose `discovery_route` is `recent_working_papers`, `recent_journals_or_books`, or `survey_or_handbook`. Backward and forward chaining accept only `backward_citation_chain` and `forward_citation_chain`.

Literature services limit how fast they can be queried. When a query fails or is refused for its rate, wait and try again, at most three times and with a longer pause each time (use the pause the service asks for, if it gives one). Then try another service. Log a query that never succeeded as its own row, with an empty `result_source_ids` and a note that gives the error and the number of attempts. A failed query is not an empty result: it never counts toward a zero-yield round. If every query in a family failed, set the family to `inaccessible` with a boundary.

No particular database or API is mandatory. Route searches according to access and field coverage, then verify substantive claims in the primary paper:

- [EconLit](https://www.aeaweb.org/econlit/) for economics-indexed discovery and subject classification;
- [IDEAS/RePEc search](https://ideas.repec.org/search.html) and the [RePEc Author Service](https://authors.repec.org/about) for economics working papers, publication records, and author disambiguation;
- [OpenAlex Works](https://developers.openalex.org/api-reference/works/list-works) for broad concept, citation, related-work, and status discovery;
- [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) for DOI metadata, bibliographic matching, relations, and update records; and
- [Semantic Scholar APIs](https://api.semanticscholar.org/api-docs/) as an optional discovery and citation-chaining route, subject to its current access terms and licence.

Journal pages, DOI landing pages, established working-paper repositories, and author-hosted manuscripts may be the best primary records. Search indexes and metadata services are discovery aids; they do not by themselves support a substantive characterization. They cover English best: for a paper in another language, follow [other-languages.md](other-languages.md#6-the-literature-search) before you judge a claim to be first.

## 3. Screen candidates and resolve versions

Keep a candidate ledger for every plausibly close result, including candidates later excluded. Record:

- source ID, discovery query or route, and claims screened;
- `disposition`: `closest`, `material_prior_work`, `material_adjacent`, `background`, `version_duplicate`, `excluded`, or `unresolved`; the kind of overlap goes in the comparison row's `relation_type`, and the size of its effect on the claim in `materiality`;
- exact overlap and surviving difference on the activated comparison dimensions;
- manuscript citation status and any characterization problem;
- temporal relation to a reasonable manuscript cutoff;
- work-family ID, screening decision, and concrete inclusion or exclusion reason; and
- next action: compare directly, add or correct a citation, distinguish the contribution, resolve access/version, or take no action.

Screen at the source-claim level. The same paper may be credited fairly for one proposition and mischaracterized for another, so separate rows when citation status, materiality, disposition, or repair differs. A material row must compare the source with every affected claim and cover every activated comparison dimension, including dimensions on which the reviewed paper remains distinct.

Do not hide excluded candidates or prefer papers that make the manuscript look stronger. An exclusion such as “different setting” is insufficient when the setting is not material to the contribution; state why the difference prevents the source from changing the claim.

Group working paper, preprint, conference, accepted, published, corrected, and retracted records that represent the same work. Distinguish a version from a companion paper and from genuinely distinct work. Record the earliest verifiable public date, the version containing the relevant proposition, the preferred current citation, and unresolved chronology. Priority turns on the earliest documented public version that contains the overlapping contribution, not automatically the journal publication year. Use correction or retraction notices when they alter source status. A legitimate earlier draft or companion paper is not duplicate publication.

Do not invent a day for a paper dated only to the month, as most working papers are. Store the first day of the month and set `first_public_date_precision` to `month` (or use `year` and 1 January); `publication_date_precision` works the same way. `verified` then means verified to that precision. A resolved work family and every `material` screening row need `first_public_date_status: verified`. If the manuscript cutoff falls inside that month or year, the order is not known: use `contemporaneous` or `unknown` unless a repository record gives the day.

Take the manuscript literature cutoff from the draft's own date, using the last day of the month when only a month is given. An undated manuscript can use the review date: set the status to `estimated` and say in `basis` that the draft carries no date. The true date may be earlier, so do not fault the author for missing work from the last few months.

A candidate read only as an abstract cannot be `material`. If it could matter and the full text is out of reach, leave it open: set `materiality` and `disposition` to `unresolved`, `citation_status` to `unknown`, and `recommended_actions` to `["resolve_access"]`; list it in `search_closure.unresolved_candidate_ids`; and give both `frontier_audit` and `search_closure` the status `bounded` with a boundary. Record the main result that the abstract states as a `reported_main_result` support record: the report prints it beside the work and says that it is known from the abstract only. If that result contradicts a claim of the paper, also add a `contradictory_result` comparison, with `confidence` no higher than `medium`, and list it in the `comparison_ids` of the screening row. The report then discusses the work with the other studies, with the same note about the abstract, and does not leave it to the author to look up.

For each genuinely close work, retain verified citation, stable link, access date, question, evidence/design object, main result, overlap, incremental difference, temporal relation, and confidence. Prefer accurate characterization to a long decorative list.

Write `source_contribution`, `overlap`, and `surviving_difference` as complete standalone sentences. The first must tell the reader what the prior work studies, how it learns about the object, and the result relevant to the comparison; the second states the exact shared dimensions; the third identifies an economically or scientifically meaningful difference without assuming that any different sample, setting, or method is automatically a contribution. Avoid audit shorthand and fragments that only become grammatical when attached to a stock clause.

## 4. Verify sources and author attributions

Use the strongest lawful source available:

1. Full primary paper plus any correction, retraction, appendix, or version needed for the proposition.
2. An official journal or established working-paper version when full text is lawfully accessible.
3. Abstract or executive summary for a narrow proposition it actually states.
4. Authoritative metadata records for authors, title, dates, DOI, version relations, and publication status only.
5. Surveys or secondary accounts for synthesis, with the underlying primary paper checked when a claim is disputed or load-bearing.

When a host refuses the download, do not keep retrying or work around the block. Try, in order: another version of the same paper in an open repository or working-paper series; the author's or institution's own page; a copy the user can lawfully supply; and last, the abstract on an official page. Say in the locator which version you read, and check that it contains the proposition you use.

For every source named in an author-facing finding:

1. Verify authors, title, date/version, outlet or status, and stable identifier.
2. State the exact proposition for which the source is used.
3. Record access scope and classify support as `supported`, `partial`, `conflict`, or `inconclusive`.
4. Check the proposition's subject, action, object, direction, magnitude, conditions, population, period, and certainty against the manuscript's wording.
5. Separate “the source does not establish this” from “the manuscript characterizes the source unfairly.”

When you clear a citation, the reason you record quotes the source's sentence beside the paper's sentence, so that a difference in object shows: weights on comparisons, for example, are not weights on treatment effects.

Bind ordered authors, title, identifiers, source type, venue, publication and first-public dates, metadata provenance, and record status to an exact hashed metadata support span. The span is a canonical JSON projection of those fields, deep-compared with the structured ledger; one projection may support every field. Work-family membership is a derived relation and requires support from every member record. Generate names in comparisons from the bound source metadata, not free-form citation prose.

Metadata cannot support a substantive result. An abstract can support only a proposition that it states at the same scope; do not infer that a full paper omits a result from its abstract. A critical or major novelty, contradiction, replication, or mischaracterization finding requires the relevant full text and defensible chronology. If access is insufficient, bound the claim.

Capture only the metadata and shortest exact support span needed for auditability, with its provenance and hash. Respect copyright, licences, repository terms, robots rules, and access controls; do not bypass a paywall or redistribute a full copyrighted work merely to preserve evidence.

### Capture exact support safely

Use `scripts/capture_external_source.py` to build a source record instead of calculating snapshot offsets by hand. Give it a JSON spec containing the review policy, the source fields, and one or more exact captures. For example:

```json
{
  "review_id": "review-001",
  "search_confidentiality": "deidentified",
  "source": {
    "id": "EXT-01",
    "title": "A Prior Result",
    "stable_id": "doi:10.1234/example",
    "url": "https://doi.org/10.1234/example",
    "accessed_at": "2026-07-14",
    "snapshot_kind": "source_capture",
    "snapshot_path": "evidence/external/EXT-01.txt"
  },
  "captures": [{
    "support_record": {
      "id": "EXT-01-SUP-01",
      "proposition": "The source reports the stated result.",
      "proposition_kind": "reported_main_result",
      "support_state": "supported",
      "access_scope": "full_text",
      "locator": "Result section, first paragraph"
    },
    "excerpt": "The shortest exact source passage needed for support."
  }]
}
```

For an abstract-only source, set `access_scope` to `abstract`, set `proposition_kind` to `reported_question` or `reported_main_result`, and leave `proposition` out: an abstract supports only its own words, so the helper copies the excerpt. Leave `finding_ids` out until the finding exists, then add it when you merge the record. `stable_id` must name one of the listed `identifiers`, written as `scheme:value`, for example `doi:10.3386/w25018` or `RePEc:nbr:nberwo:25018`; a repeated prefix or a DOI address in the value is normalized.

Run the command without write flags first. The helper requires `spec.review_id` to match the target review identity in `run.json` and/or `findings.json`; if both files exist, their identities must also agree. It then stages LF-only UTF-8 bytes, re-reads the staged file, derives character spans and hashes from those bytes, validates the source definition plus trust-spine support joins, prints the v0.4 fragment, and changes no package file:

```text
"$REVIEW_PYTHON" "$SKILL_ROOT/scripts/capture_external_source.py" review/supporting capture-spec.json
```

For deliberate fragment construction before a review directory exists, use `--standalone`. This exception is explicit, dry-run only, and cannot be combined with `--write`; once a target review exists, its identity is still enforced.

After inspecting the fragment, add `--write` to atomically create the snapshot. Add `--fragment-path evidence/external/EXT-01.source.json` to retain the validated fragment as a sidecar. Existing destinations are refused unless `--replace-existing` is also explicit. The helper does not silently merge `external-sources.json`; merge the emitted source deliberately, complete work-family/frontier links, and run full package validation.

To bind structured bibliography fields, add the complete `bibliographic_metadata` object to `source` but omit `field_support_record_ids`, then add `metadata_projection` with a `support_record_id` and locator. The helper writes one sorted, compact canonical JSON projection, maps every required metadata field to it, and validates the deep field values immediately. Do not use a metadata projection for substantive results.

## 5. Compare contributions fairly

Assess each manuscript claim separately. Possible verdicts are:

- supported within the documented scope;
- supported if narrowed;
- literature positioning is incomplete but the contribution survives;
- materially overstated;
- contradicted by a verified antecedent; or
- bounded by search, access, or chronology.

Compare the paper to the closest alternatives on the dimensions it actually claims. A new setting is not automatically weak: ask whether it changes the economic answer, mechanism, measurement, external validity, equilibrium, or decision relevance. Likewise, shared data, method, or setting alone does not establish that two papers make the same contribution.

Audit credit generously but exactly. Preserve the prior paper's qualifiers and distinguish what it establishes, suggests, assumes, measures, or leaves open. Also state the reviewed paper's genuine surviving difference. Never turn overlap on one dimension into a global “not novel” verdict.

Keep the canonical comparison at the source-claim level because one work may bear differently on several manuscript claims. In the author-facing report, synthesize those rows by intellectual work or resolved work family. Name one preferred version, describe the work once, combine only distinct result and difference sentences, and then assess each manuscript claim once. A source appearing in several claim rows or several versions must not appear repeatedly as if it were several papers.

One verified antecedent can falsify an absolute “first” claim. No finite search can prove universal priority. The strongest defensible positive conclusion is: “No closer antecedent was found within the documented search scope as of [date].”

## 6. Decide whether a missing paper matters

A not-cited work becomes an author-facing concern only when all of the following hold:

- it is distinct from a version already cited;
- it predates a reasonable manuscript literature cutoff, or the manuscript has otherwise undertaken to cover that period;
- verified overlap bears on a central novelty, contribution, credit, method, or interpretation claim; and
- adding or discussing it would materially change the claim, comparison, or reader's understanding.

Classify a post-cutoff source as a frontier update, not an author omission. Treat genuinely contemporaneous independent work neutrally as parallel work unless evidence supports a priority statement. Material adjacent work may merit a suggested citation; context-only work is optional. Do not manufacture a “missing literature” comment from keyword similarity, prestige, or a desire to lengthen the bibliography.

When citation is warranted, name the precise proposition it supports, the manuscript claim it changes, and the best insertion point. Adding a citation without narrowing or distinguishing an overstated claim is not a sufficient fix.

## 7. Stop only at documented closure

Search may stop without a fixed paper count only when all of these conditions hold:

1. Every material claim in the inventory has completed or explicitly bounded search coverage.
2. Complementary concept/object and design/model/evidence routes have been run, with backward and forward chaining from salient candidates when available.
3. Every plausibly close result retained from those routes is screened and every exclusion has a concrete reason.
4. Work families, public dates, and material chronology are resolved or explicitly bounded.
5. Current-frontier coverage is complete through claim-appropriate working-paper, publication, book, or synthesis routes, and two successive reasonable expansion rounds—new synonyms, citation chains, surveys, authors, or repositories as appropriate—use distinct logged searches and produce no new `closest`, `material_prior_work`, or `material_adjacent` work.
6. No unresolved candidate could reasonably change a novelty, attribution, or missing-citation verdict.

Before you finish, go back over every source you found but did not use. Use those that bear directly on the main claim, including any that support the paper, and make sure each of the others has a reason for being left out. Before you write that earlier work finds an effect, open every hit whose title or abstract points to no effect or the opposite one. Name in the report any such study that you could not open.

Record the route coverage, expansion rounds, unresolved items, stopping basis, and assessment date. A paper count, time limit, or one empty query is not closure. If a condition cannot be met, preserve completed work and set the affected claims and frontier state to `bounded`.

## 8. Write constructive findings

Report a literature concern only after the relevant manuscript claim, external proposition, chronology, and overlap have been verified. In the standard detailed-comment structure:

- **Issue** names the claim-specific problem and consequence without a generic instruction to “engage more literature.”
- **Relevant text** quotes the manuscript claim; add a compact source-supported comparison when needed, clearly labeled as external evidence rather than manuscript text.
- **Concern** explains the exact overlap, why it affects novelty, credit, or interpretation, and what contribution remains.
- **Suggestions** gives the minimum proportionate repair: narrow a sentence, correct an attribution, add and place a comparison, explain a difference, or resolve an uncertain version. Separate required corrections from optional context.
- **Status** appears last.

A result you checked must reach the author:

- If the paper leans on a citation and the source turns out to be about something else, write at least a minor comment that says only what you checked. For example: “The abstract of this article is about multinational firms and does not mention how early small firms adopt technology. Please cite a study that measures adoption by firm size.” Do not leave the claim `bounded` with no comment.
- Record a study that points the other way on a central claim as a `contradictory_result`. The report then names it, even when only its abstract could be read.
- For every comparison it shows, the report prints `source_contribution` and `surviving_difference`, so write these two for the author. `overlap` stays in the evidence file; what the two papers share is clear from the claim and the study's result.
- The report also names every candidate left `unresolved`, with the main result recorded for it, and asks the author to check it. Use that state for works that could matter, not for every search result you did not open.

Name the paper wherever its result is used, in every comment and not only in the literature section. “Recent theoretical work” tells the author nothing they can check. Keep the conditions that a source attaches to its result, and any finding in it that weakens your own point. For an estimate that is not statistically significant, write "finds no significant effect"; "finds no effect" says more. When a number comes from an earlier version than the one you cite, say so.

Use fair temporal language, avoid allegations of intent, and state what evidence would change the assessment. If search found no material problem, preserve the checked-clean claim coverage in canonical evidence; do not invent a comment to display the work.

When one or more verified public comparators materially change the contribution assessment, add `## Closest literature and key differences` after `## Is the argument convincing?` and before the detailed comments. Start with the bottom-line contribution judgment. Then discuss each distinct intellectual work once: explain its question, evidence or model, relevant result, and the difference that may leave room for the reviewed paper. Describe at most the three or four closest studies, contrary ones first; when a claim rests on only one, say so. The report prints every study whose row is `material`, contradicts a claim, or asks the author to cite or compare it. Give a further study of that kind one short sentence per field. Leave a less close one `adjacent`, without such a request, and name it, with its result, in the comment on earlier work. Record each comparator's venue, year, volume and pages or DOI, and author names with their diacritics, in `bibliographic_metadata`; the report prints the venue and DOI. Close by stating whether each material manuscript claim is supported, convincing only after narrowing, incompletely positioned, overstated, contradicted, or bounded; give the strongest fair restatement and the minimum concrete revision from the claim and screening ledgers.

Copy the paper's own sentence into `claim_text` whenever one sentence states the claim. The report prints a sentence of the paper in quotation marks and a summary without them.

Write `fair_restatement` as the actual sentence the author could substitute for the disputed claim, not as an instruction such as “narrow this claim.” It says only what the paper or the cited work shows, with the qualification that the comparison row carries. The field may not be empty, so when the paper has no result to restate, leave a marked slot in its place, such as “the rule changes debt by [difference after ten years]”, and say in `assessment_note` what must be shown first. Put the editing instruction in `recommended_change`, and give the study the year of its `publication_date`, which the citation prints. Keep author-facing rationales free of source IDs, ledger codes, and workflow terminology.

Write this section as ordinary referee prose, not as an audit log or annotated bibliography. Avoid repeated stock clauses such as “the overlap is specific” or “the reviewed paper remains distinct because,” and do not open the sentence on each work in the same way, for example with “Both papers.” Do not repeat one work for each claim. A detailed comment names a study and the result it uses, and does not describe again a study that this section describes. Do not replace named work with “deidentified checks found prior work”: deidentification governs outbound queries, not disclosure of verified public results to the author. Keep background, context-only, partial, conflicting, or inconclusive comparisons out of affirmative prose.
