# Changelog

All notable changes to Econ Review are recorded here. Versions follow
[Semantic Versioning](https://semver.org/), and each release is tagged
`econ-review--vX.Y.Z`. The version is declared in both
`econ-review/.claude-plugin/plugin.json` and `econ-review/.codex-plugin/plugin.json`.

## 0.5.2 — 2026-12-26

### Reports made without LaTeX

- Simple formulas print as formulas: `$\beta_1 \le 0.5$` is now β₁ ≤ 0.5. A
  formula with a fraction, a sum or a matrix still shows its LaTeX code.
- Quotations are upright, as in the report made with LaTeX. Before, English
  letters were slanted beside upright Chinese, Japanese or Korean ones.
- The comma stands on the left of its space in simplified Chinese and Japanese.
- In both kinds of report, letters such as 𝒳 and X stay different.

### Reading PDFs

- Two-column papers in any language: paragraphs of the two columns, and the
  lines beside a table or figure, are now read one column after the other. A
  note or source line ends a table that spans both columns.
- A table with rules between its columns but none at its sides keeps its first
  and last column.
- Papers in Chinese, Japanese and Korean: titles that stand apart from the
  number of their table or section are found, section numbers such as ３－２
  are recognized, and a caption printed in two languages counts once.
- A caption between two plots of the same size takes the plot that it belongs
  to. Before, the crop often showed the other plot.
- Crops of tables and figures stand in the right place in PDF files whose page
  coordinates do not start at zero.
- An invisible mark of InDesign no longer counts as a lost symbol.

### Checks

- Half-width kana (ﾃﾞｰﾀ) match ordinary ones, ranges such as 第2页至第4页 are
  read as ranges, and `$−1万` is an amount of money, not a formula.
- A search finds a full-width number or word that is divided at a line end. A
  search in English only is refused for a Chinese, Japanese or Korean paper,
  also when the paper has a long list of English references.
- "Figure 1" no longer passes as the label of Table 1, and "Equations
  (3.1)-(3.4)" no longer includes equation 2.

## 0.5.1 — 2026-12-26

- Comment headings now write `PDF p. 23` instead of `p. 23`. The number has
  always counted the pages of the PDF file, which a journal article often
  numbers differently.
- The check compares the page of each quoted passage with the page on which the
  text stands. Before, a wrong page could reach a heading. A review that an
  earlier version finished stays valid.
- Review Desk development uses TypeScript 6. The installed Review Desk does not
  change.

## 0.5.0 — 2026-12-26

### Papers in Chinese, Japanese, and Korean

- Econ Review now reviews papers in Chinese (simplified or traditional),
  Japanese, and Korean. The report is in English and quotes the paper in its own
  language. Suggested wording for the paper is in the paper's language.
- The PDF report shows these languages with or without LaTeX. You do not need to
  install a font.
- Headings, captions, and places such as 第三节 and 表1 are recognized. A
  comment that says the paper leaves something out needs a search in the paper's
  own words; a search with English words alone is not accepted.
- A scanned paper needs the Tesseract data for its language. If the data are
  missing, the reading step says which.
- The reviewer has a new guide to these papers: the names of research designs in
  each language, what to check in the writing, and where to search the
  literature. An empty search in an English index says nothing about work in
  these languages, and the guide tells the agent not to rely on it.
- Papers in Arabic or Hebrew are not supported, and the agent says so at the
  start.
- A quotation from a Korean paper can still show a space inside a word where the
  paper only ends a line.

### The report

- The PDF report made without LaTeX now shows Greek letters and mathematical
  signs in every paper, English ones included. They were empty boxes before.
  Formulas in LaTeX notation, such as `$\rho$`, still appear as they are typed.
- If no font has a letter, the report stops and names the place instead of
  printing an empty box.
- If LaTeX lacks a package or font, the report is made without LaTeX, and a note
  says what is missing. Tectonic can now make the report, and a second LaTeX job
  on the computer no longer stops it.

### Reading PDFs

- Two-column papers with widely spaced lines, in any language, are read one
  column after the other. Before, the lines of both columns could be mixed. Most
  pages whose order is still uncertain have a warning.

### Dependencies

- `requirements-docling.txt` pins Docling 2.159.1 (was 2.148.0), the optional
  local proposal backend.
- Review Desk is rebuilt with minor updates to its build tools. What it shows
  does not change.

### Upgrade notes

- The core Python packages are the same as in 0.4.0, so setup keeps the private
  environment. If you added Docling to it, install Docling again with the
  commands in the 0.3.3 notes below; until then the older copy is not used.
- The package is about 3 MB larger to download and takes about 6 MB more disk
  space, because it includes the fonts.
- A review that an earlier version finished stays valid. You do not need to
  finalize it again.
- These changes were tested only on macOS.

## 0.4.0 — 2026-12-25

This release fixes the problems that stopped or distorted finished reviews,
makes the reports shorter and more accurate, and adds checks for four more
research designs. Reviews finished with 0.3.3 still validate unchanged.

### Finishing a review

- A review with a finding under "Other major issues" can be finished again.
  Since 0.3.0 the report no longer printed the IDs that its own check looks for,
  so finalization failed (#46).
- `finalize_review.py --preflight` lists every remaining problem at once, names
  the finding each one belongs to, and changes nothing. A problem that occurs in
  many places is stated once with its count; `--all-errors` prints every place.
  Preflight also finds layout problems in the PDF and files that block the
  delivery folder. A damaged file gives a list of what to fix instead of a crash.
- The finalizer records the delivery step itself and writes every generated
  file. Quick reviews with writing comments no longer need a hand-written
  introduction.
- Parallel requests, such as the same statistic for two samples, and ordinary
  phrases such as "was written," or "block = 4 quarters" no longer stop
  finalization.
- Finished reviews record the Econ Review version that wrote them, so later
  changes in report wording do not invalidate them. A review finished by an
  earlier release stays valid as delivered; finalizing it again applies the
  current rules, and the command says so.
- Finalizing into a separate delivery folder no longer deletes your own files
  there. An unknown file stops it before anything is changed.
- The skill includes a finished quick review and a finished full review as
  examples, lists which files are written by hand in each mode, and says how to
  resume a review in a new session.

### The report

- Repair steps are no longer lost. Earlier versions dropped a suggestion when
  40% of its words had already appeared, so a request to cluster by industry
  could vanish after a request to cluster by state. This also happened in 0.3.x,
  although the 0.3.0 notes said it could not.
- When no journal is named, the report opens with a technical verdict: whether
  the main claim is supported, and whether the paper must narrow its claim, needs
  new analysis or a new solution, or both. The reason for the missing
  recommendation stands beside it.
- The report and the revision plan name the comments to settle before you reword
  a number or a claim, because that work can change the results. "Other major
  issues" lists comments by number and title instead of repeating them.
- Comments no longer end with a routine "this shows X, not Y" sentence, and minor
  and editing comments no longer end by saying what is not affected.
- The revision plan is shorter. Each item gives the main repair, where to make
  it, replacement wording if there is any, and how to tell that it is done. The
  comment holds every step.
- Suggested wording is checked against the whole review. It may not repeat a
  cause, number, sign or scope that another comment disputes, and it keeps the
  unfavorable part of a result.
- Cited studies carry the year of the published version. A study that
  contradicts a claim is reported with its result, even if only its abstract
  could be read. Other works that a comment uses are listed with a full reference
  at the end of the report.
- Comment headings start with the section, table or figure where the package
  knows it.
- A quick review says so under the report title, and says when the writing was
  not checked.
- A new review cannot recommend Accept while a critical or major comment is
  open, or Reject without a principal concern. In a later round, a Reject may
  instead rest on a critical or major comment that you set aside; the report
  names it.
- When the only main concern is what the paper adds, the report no longer says
  that its main claim is not supported.
- In the PDF, significance stars, text after "<", dollar ranges, links and
  quotations print as written. Long formulas, commands and addresses break across
  lines, and a comment's issue, quotation and first lines of explanation stay on
  one page. The fallback renderer no longer stops on starred estimates.

### Checking the evidence

- Before a comment says that the paper leaves something out, the review
  searches the paper for it. The places read and the words searched for are
  recorded in `evidence/verification.md`.
- `stat_recompute.py` allows for rounding, so correctly rounded table numbers
  are no longer called a mismatch. It also checks p-values, significance stars,
  confidence intervals, differences, percent changes and two-group comparisons
  of a yes-or-no outcome.
- A proof is called wrong only with a counterexample, a failed step, or a
  theorem whose condition is not met. Otherwise the review asks a question.
- Working papers dated only to a month or year can count as earlier work.
- A citation that does not support its sentence now leads to a comment, or is
  named as one that could not be checked.
- Ranges and derived numbers in a comment come from one stated case and carry
  their assumptions. When one comment changes the sample or finds that two
  policies move together, later tests and comparisons depend on it. When two
  comments push an estimate in opposite directions, the review says which way the
  balance goes or which check would settle it.
- For model papers, the review checks which agents' problems and equilibrium
  conditions are displayed and which are only asserted.

### Research designs

- New checks for randomized and survey experiments, shift-share and examiner
  instruments, synthetic control, and local projections and VARs. Each is used
  only when a headline claim relies on that design, cites the sources it was
  checked against, and says what a reviewer should not ask for.
- Corrected guidance for difference-in-differences, instrumental variables,
  regression discontinuity, clustering, and sensitivity to omitted variables.
  Points on which econometricians disagree are described that way.
- The advice on the level of clustering covers both the design-based and the
  model-based view, and gives the minimum that they share for ordinary panels.

### PDF papers

- Full reviews of a PDF can record economic terms, not only single symbols, in
  the terminology map.
- Papers read with OCR on every page no longer fail when they have figures or
  equations, and one odd symbol no longer replaces a page's good text with OCR.
- Double-spaced and line-numbered manuscripts read as continuous text, and a
  sentence that runs over lines, blocks or pages can be quoted.
- A table, figure or equation that the program cannot read can be marked as
  covered once the reviewer has read it on the page image.

### Second and later rounds

- `round_reconciliation.py --start` opens the next round from your saved Review
  Desk decisions. Each round has its own folder, such as `review-round-2`, and
  finalizing stops before it can overwrite an earlier report.
- A review can record that the paper still has a problem you chose to set aside,
  instead of failing to finalize. When you set a critical or major comment aside,
  the README and the report say so.
- A comment that was resolved, replaced or set aside cannot come back under the
  same ID in a later round.
- When no comments are open, the README, report and revision plan say so.

### Review Desk

- Decisions are no longer lost when a review is open in two tabs, when a new
  round starts, or when they come from a computer with a fast clock.
- Reviews of a paper with an online appendix open, and each quoted passage is
  checked against the document it came from.
- Comments have the same numbers as in the report.
- The installed Review Desk shows its interface in a sans-serif font, Arial where
  the computer has it, and code in a monospace font. A missing font setting had
  left most text in the browser's default font, often Times. In a window about
  800 pixels wide, items in the top and bottom bars no longer overlap.
- Two similar repair instructions, such as "Correct Table 1." and "Correct
  Table 10.", are both shown.
- The tools that build Review Desk are updated, which removes a critical Vite
  problem. It could affect only a developer who exposes the development server to
  a network, not the installed Review Desk.
- The development version of Review Desk now runs on Vite alone. The unused
  hosting setup (Vinext, Next.js, and Cloudflare) is gone, and with it about 350
  packages. `npm start` no longer answers other computers on the network. The
  commands keep their names, and the installed Review Desk does not change.

### Setup

- The install prompt has your agent clone the repository and read the full guide
  there. When Python packages cannot be installed, setup names the likely cause.
- Setup prints the installed version, and explains what to do when a skills
  folder is a symbolic link.
- Pillow 13 and pypdf 7 are allowed. They fix published security problems in the
  libraries that read images and PDFs. Python 3.10 keeps Pillow 12.3, because
  Pillow 13 needs Python 3.11.

### Documentation

- The bundled sample review is new. Version 0.4.0 wrote it on the same
  demonstration paper, and it no longer suggests never-treated controls, which
  that paper does not have. Four separate AI checkers compared it with the paper
  and the cited studies, which led to about 60 corrections before publication.
  They also named points that the review had missed, such as firms assigned to
  the municipality of their headquarters. These were not added as comments.
- The review guidance asks for upgrade conditions that tell the author what to
  do instead of naming the result to obtain, and for replacement text that also
  covers a neighboring sentence when the change would make it wrong.
- Both READMEs now say what a first-time user needs to know: a PDF paper needs
  Poppler, a recommendation needs a target journal, the next round needs the
  decisions exported from Review Desk, and papers in Chinese, Japanese, Korean,
  or Arabic are not supported yet. The Review Desk animation shows the new
  sample.

### Upgrade notes

- Finalizing an old, unfinished or reopened review with 0.4.0 applies the new
  checks, including the search behind each comment about something missing. A
  comment about something missing also needs one sentence that says so.
- A PDF that 0.3.3 ingested needs `--force` to be ingested again, and block
  numbers can change. Keep the existing ingestion for a review in progress.
- Reviews that use the new freedoms may not validate with a 0.3.3 copy.
- The core requirements changed, so the next setup builds a new managed Python
  runtime instead of reusing the 0.3.3 one. This needs network access. Docling
  is not in the new runtime; to keep using it, reinstall it after setup with the
  commands in the 0.3.3 notes below.

### Credits

- Asking for a named failing step or a counterexample before calling a proof
  wrong is an idea adapted from
  [Davidvandijcke/coarse](https://github.com/Davidvandijcke/coarse) and
  [gyf9712/stat-theory-skills](https://github.com/gyf9712/stat-theory-skills)
  (both MIT; idea only, no code copied).
- The work on missing information, proof claims and recomputed numbers was
  guided by published tests of AI reviewers ([arXiv 2611.12820](https://arxiv.org/abs/2611.12820)
  and [arXiv 2611.17052](https://arxiv.org/abs/2611.17052)).

## 0.3.3 — 2026-11-07

A dependency release. Docling, the optional local proposal backend, moves to
2.148.0, the fallback PDF renderer moves to ReportLab 5.1.0, and the bundled
Review Desk moves to KaTeX 0.19.1 and React 19.3.1. In the skill itself, only
the version number, these two requirement pins and the Review Desk bundle
change. The instructions, gates and scripts are unchanged, so reviews made with
0.3.2 validate and finalize unchanged.

### Dependencies

- `requirements-docling.txt` pins Docling 2.148.0 (was 2.102.1). OSV lists 8
  GitHub security advisories against 2.102.1, one rated high, and none against
  2.148.0. Econ Review runs Docling only on PDFs. The high-severity advisory
  concerns Docling's LaTeX backend with the Tectonic TikZ engine, which Econ
  Review does not use. The update brings docling-parse 7 and docling-ibm-models
  4, and on macOS it no longer holds transformers below 5.9.0. Docling's
  RapidOCR engine now defaults to PP-OCRv6 models. Docling output remains a
  non-authoritative proposal beside the canonical page and block map.
- `requirements-core.txt` pins ReportLab 5.1.0 (was 4.5.1). The bundled sample
  review's fallback PDFs, at Letter and A4 sizes, are byte-identical to those
  made with 4.5.1.
- The Review Desk bundle is rebuilt with KaTeX 0.19.1 (was 0.18.10) and React
  and React DOM 19.3.1 (was 19.2.7), plus minor and patch updates to its build
  tooling. Its KaTeX fonts are unchanged.

### Upgrade notes

- The core requirements changed, so the next setup builds a new managed Python
  runtime instead of reusing the 0.3.2 one, which needs network access, and
  installs the new Review Desk. Rerun the standalone install prompt; after a
  native plugin update, ask the agent to run econ-review-setup as usual.
- Setup leaves the 0.3.2 runtime in place, but the new runtime does not include
  Docling, and setup never installs optional backends. To keep using Docling,
  reinstall it after setup. Here PYTHON is Python 3.10 or newer and SKILL_ROOT
  is the installed econ-review directory; add `--local PROJECT_DIRECTORY` after
  `--runtime-path` for a project-only setup:

  ```sh
  RUNTIME_PY="$(PYTHON SKILL_ROOT/scripts/setup_econ_review.py --runtime-path)"
  "$RUNTIME_PY" -m pip install -r SKILL_ROOT/requirements-docling.txt
  ```

  Until you do, `--semantic-backend auto` ingests without a Docling proposal
  and `--semantic-backend docling` fails. With `--allow-model-downloads`, the
  first Docling run downloads about 32 MB of PP-OCRv6 OCR weights into the new
  runtime, plus any Docling layout and table models not already in the Hugging
  Face cache.

## 0.3.2 — 2026-11-07

A documentation patch release. In the skill itself, apart from the version
number, only one citation in the RDD gate changes: both of its links and its
verification date. The scripts, requirements and Review Desk bundle are
unchanged, so reviews made with 0.3.1 validate and finalize unchanged.

### Documentation

- The RDD gate cites the `rdrobust` and `rddensity` GitHub repositories. The
  earlier rdpackages.github.io pages for each package now only redirect there.
- The README and its Chinese translation say that the bundled sample review
  suggests never-treated controls, which the demonstration manuscript does not
  have: every municipality is connected by 2018. Since 0.3.0 the DiD gate says
  never to recommend never-treated controls when every unit is eventually
  treated. The sample itself was not regenerated.

## 0.3.1 — 2026-11-07

A patch release: installer messages that say what will actually change, Python
discovery on macOS, a wider synced-folder check, and documentation and test
fixes. Rerun the standalone install prompt to pick it up. After a native plugin
update, ask the agent to run econ-review-setup as usual; the core requirements
and the Review Desk bundle are unchanged, so it reuses the managed runtime and
the installed Review Desk. Reviews made with 0.3.0 validate and finalize
unchanged.

### Fixed

- `scripts/install.sh` finds a supported Python when `python3` is too old. On
  macOS, `python3` often stays the system 3.9 after a newer Python is installed;
  the script now tries `python3`, then `python3.14` down to `python3.10`, then
  the same names in `~/.local/bin` (where `uv python install` puts them), and
  uses the first 3.10+ interpreter for every step. When none is found, and when
  `setup_econ_review.py` runs under a too-old Python, the message says to rerun
  with the versioned interpreter, for example `python3.12` instead of `python3`.
  README and INSTALL now say that 3.15 worked in a macOS test but that some
  dependencies do not yet ship ready-made 3.15 packages, so 3.13 or 3.14 is the
  safer choice.
- Dry-run and re-run messages say what will actually change. A dry run against a
  current install said "Would already current" and promised a core-requirements
  install for a runtime it would reuse. It now says "Would keep current", says
  when a runtime would be created or replaced, and reports a current runtime
  record and Review Desk launcher. A re-run still rewrites the runtime record,
  which restores its private permissions, but reports it as already current.
  When no skill files changed, the restart hint becomes a note to restart only
  if the client does not list Econ Review yet, and `install.sh` no longer prints
  the hint on a dry run. Showing a notice only when there is something to act on
  is an idea adapted from
  [Spark-To-Paper-Skills/paperjury](https://github.com/Spark-To-Paper-Skills/paperjury)
  (MIT; idea only, no code copied).
- The synced-folder warning now covers Box and any macOS File Provider folder. A
  folder under `Library/CloudStorage/` (such as `Box-Box` or `pCloudDrive`) is
  reported with its provider's name, and a top-level `~/Box` folder counts as
  Box. Before, the confidentiality question was never asked for these folders.
  An Overleaf project still gets only the Overleaf notice.
- The delivered `review/README.md` reprints the Review Desk launch command
  without changing anything. It told the agent to rerun support setup, which
  takes the setup lock, rewrites the runtime record and can rebuild the runtime.
  It now adds `--dry-run`, which prints the same command, and tells the agent to
  offer the real setup if that dry run would create the runtime or install
  Review Desk or its launcher. `SKILL.md` gives the same rule. A review
  finalized by 0.3.0 keeps its earlier README until it is finalized again.

### Changed

- The review never judges whether a manuscript, or a passage in it, was written
  with AI. Prose style is not evidence of how a paper was produced, and
  automated detectors often misclassify writing by non-native English speakers
  (Liang et al. 2023, [arXiv:2304.02819](https://arxiv.org/abs/2304.02819)).
  Formulaic or unclear prose is still raised as an editing comment about its
  effect on the reader, and verifiable defects, such as a reference that cannot
  be found or leftover assistant or placeholder text, are still reported as
  those defects.

### Added

- A "Report a missed issue" form for a real problem the review did not raise,
  and a "What went wrong" choice plus model and version fields on the
  bad-comment form. The version field is optional, because a standalone copy
  does not show its version. The form structure is adapted from
  [blader/humanizer](https://github.com/blader/humanizer) and
  [Spark-To-Paper-Skills/paperjury](https://github.com/Spark-To-Paper-Skills/paperjury)
  (both MIT; idea only, labels written fresh).
- Benchmarks: each evaluated case reports `active_substance_count` and
  `active_writing_count`, so that required-issue recall can be read against how
  many findings a package has. The idea comes from the
  [Dawes-Institute/ai-peer-review-benchmark](https://github.com/Dawes-Institute/ai-peer-review-benchmark)
  write-up (MIT; idea only, no code copied).
- `CITATION.cff`, so GitHub offers "Cite this repository" for researchers who
  cite the tool. Its `version` and `date-released` are bumped with the plugin
  manifests, and a test checks that the versions agree.

### Documentation

- INSTALL no longer says that `install.sh` accepts `--check` (only the Python
  installer does) or that the installer prints the Review Desk integrity check
  (the printed launch command does, with `--check` appended).
- The plugin manifests now say to run econ-review-setup after a direct plugin
  install and again after each plugin update, as README and INSTALL already did.
- `SKILL.md` links the DiD, IV and RDD gates by file, and `docs/DEVELOPMENT.md`
  says that the fixture PDF checks need latexmk plus LuaLaTeX.

### Tests

- The fixture finalizer check and the stale-PDF check skip with a reason when
  latexmk or LuaLaTeX is missing, because the fixture records the
  latexmk-lualatex renderer. The fixture's validator check still runs without
  TeX.
- The MarkItDown tests ask the same question as `pdf_ingestion.py doctor` (the
  pinned package in this runtime plus its command) instead of only looking for a
  `markitdown` command on `PATH`, which failed when the command came from
  another environment.
- The active-content PDF fixture builds its document JavaScript directly instead
  of calling the deprecated `PdfWriter.add_js`, so the file runs clean with
  deprecation warnings treated as errors.
- New tests cover the `install.sh` Python fallback, the dry-run and re-run
  messages, the Box and File Provider notice, and the delivered README's dry-run
  command.

## 0.3.0 — 2026-11-07

A security, install-layout, PDF-ingestion and report-generator release. Rerun
the standalone install prompt to pick it up. After a native plugin update, also
send "Run econ-review-setup now and finish its user-level setup with Review
Desk." so the shared Review Desk moves to this release's bundle. It is a minor
release because the standalone layout, PDF ingestion and generated
reports all change; v0.2.3 was planned but never tagged, and its changes are
included here.

### Security

- Explicit math spans in reports are now checked against an allowlist of
  math-typesetting commands before they reach LuaLaTeX. The previous denylist
  missed `\InputIfFileExists` and `\makeatletter\@input`, so TeX copied from a
  hostile manuscript into `$...$` could read a local file into the delivered
  PDF. Spans containing `@`, `^^` escapes, control characters, or any file,
  Lua, category-code, or expansion command are now rejected with a message that
  names the offending token, and so are spans with a bare `%` or `#` or
  unbalanced braces, which would otherwise fail the compile without saying
  why. Bare `Var(...)`/`Cov(...)` in prose are typeset as math only when the
  argument is made of identifier characters. Shell escape stays disabled; `openin_any=p` is
  deliberately not used because it breaks LuaLaTeX font loading.
- The allowlist also leaves out `\not` and `\smash`, whose unicode-math and
  amsmath definitions look up a command named after their argument, and every
  command that errors or lacks a glyph in either bundled math font (such as
  `\Box`, `\intercal`, and `\Cap`). Such spans are now refused with a named
  command instead of passing the check and failing the render. `\hdots`,
  `\notag`, and `\nonumber` are accepted. `references/output-contracts.md`
  lists the usual rewrites, for example `\not\in` to `\notin`.
- The bundled Review Desk now renders math with KaTeX 0.18.10 throughout
  (previously 0.16.47 markup with 0.17.0 styles), outside the
  GHSA-238p-pmpm-9mq7 range. `econ-review/assets/review-desk.zip` is rebuilt.
- The viewer's development and hosted toolchain moves to Next.js 16.4.5 and
  postcss 8.5.32, clearing the critical Next.js advisory and the postcss,
  nanoid, and source-map-js advisories. The installed Review Desk does not use
  Next.js.

### Fixed

- PDF ingestion no longer fails on two common economics layouts. Text that runs
  past the page edge (an overfull regression table, including Table 2 of the
  bundled demo paper) is clipped to the page box and reported as a page
  warning that the exhibit is probably cut off, instead of failing verification
  with "invalid or out-of-page bounds". Landscape pages (`/Rotate 90` or `270`,
  as from `pdflscape`) are recorded in their displayed orientation, so the
  render-size check matches. A failed verification now says what to do next.
  Regression tests cover both layouts and an end-to-end ingest of the demo
  paper.
- Updates are idempotent again. Running a bundled script from the installed
  skill (the INSTALL verification step, or `finalize_review.py` during every
  review) wrote `__pycache__`, and the next update then backed up an unchanged
  copy as "Preserved modified prior copy". Bytecode caches for declared modules
  no longer count as edits (an otherwise current copy has them deleted, so
  Python always loads the verified source), `install.sh` ignores the Python installer's state
  file, and a byte-identical copy left by `install.sh` is replaced without a
  backup. An older copy without an install record (such as one from
  `install.sh` before 0.3.0) is still backed up, because local edits cannot be
  ruled out, but it is reported as "Preserved prior copy" rather than as
  modified.
- "Comment N" now means the same issue in every document. The revision plan
  labels each item with its referee-report number (`Comment N`) or its
  editing-comment number (`Editing comment N`) instead of numbering its own
  items, and editing-comment cross-references say "Editing comment N". Within
  a priority level the plan lists prerequisites first and otherwise keeps the
  report's order of importance. The validator accepts the new labels and
  packages finalized by earlier releases, including their "Comment N"
  editing-comment cross-references. `finalize_review.py --check` re-renders the
  plan with the 0.3.0 numbering, so finalize an older package again to bring
  it current. Review Desk's own numbering and Suggestions text are unchanged
  in 0.3.0: it still numbers every comment "Comment #N" in list order and merges
  `fix.what` and `fix.how` only when one repeats the other.
- Suggestions drop most restated repairs. Sentences of `fix.how` that restate
  `minimum_repair` or `fix.what` in other words are dropped, and Concern drops
  sentences that restate the Issue. Exact-substring checks missed these
  paraphrases, which appeared in about ten comments of the bundled sample; the
  heuristic still misses some. A sentence is never dropped when it states a
  contingency, adds a number, quoted text or identifier (such as `DOI` or
  `F`), or adds a content word other than a generic repair verb. Words in any
  script count (Chinese, Japanese and Korean text is compared by character
  pairs), and locators such as "Sec. 3" or "p. 7" are not split. The revision plan's Action line keeps the
  full `fix.how`, merging only exact repeats as before.
- Verbatim quotes rejoin the line breaks of the PDF text layer (a line ending
  in a hyphen keeps the hyphen and joins without a space, and Windows line
  endings are normalized), and the comment guidance asks for quotations that
  run to a sentence boundary and keep the words the concern depends on.
- The revision plan names a target tier in prose ("a leading field journal")
  instead of the schema value `leading-field`.
- Comparator citations in "Closest literature" print the venue and DOI.
- The delivered `review/README.md` explains how to open the review in Review
  Desk, that decisions are stored per browser and port, and the round-2 steps;
  its contents sentence lists only the documents the PDF contains.
- Standalone installs no longer copy the native-plugin payload
  (`.claude-plugin/`, `.codex-plugin/`, `skills/`). With it, Claude Code loaded
  a standalone copy as the namespaced `econ-review@skills-dir` plugin and Codex
  listed `econ-review:econ-review` twice plus the plugin-only
  `econ-review-setup`, so the short `/econ-review` and `$econ-review` names did
  not work. Both installers replace an older plugin-shaped copy atomically, and
  an unmarked plugin-shaped legacy Codex copy is recognized as generated.
- `validate_skill_package.py` has `plugin` and `standalone` profiles; the
  default `auto` profile applies the plugin contract whenever any plugin
  payload is present.
- The public-release contract now declares the bad-comment issue form, both
  README sample screenshots, and `README.zh-CN.md`, so `build_public_release.py
  --check` passes and release archives keep the Chinese README. A new test
  requires every tracked file to be declared.
- The severity rules and completion stop-conditions in `SKILL.md` now come
  before the workflow, inside the part of the skill that is re-attached after
  context compaction.
- Installer tests no longer inherit an exported `CLAUDE_CONFIG_DIR` or
  `CODEX_HOME`, and viewer-dependent tests skip when the viewer is not built.

### Added

- Before a review, the skill asks whether the user is an author or has the
  journal's permission when the request reads as refereeing someone else's
  manuscript, and summarizes the AEA, Econometric Society, Elsevier and
  Springer Nature reviewer AI policies (checked 2026-11-06) in
  `references/red-lines.md`. The Reject/R&R recommendation stays in the report.
- `econ-review/scripts/review_location.py` reports when `review/` would be
  written into an Overleaf project in Dropbox, another Dropbox, iCloud Drive,
  OneDrive or Google Drive folder, or a git work tree, including through a
  symlinked folder, so the agent asks first. The default location is
  unchanged.
- The DiD gate covers universal rollouts (no never-treated controls, where
  not-yet-treated comparisons run out, normalization of fully dynamic event
  studies, citing Borusyak, Jaravel and Spiess 2024) and bad controls read as
  mechanism evidence; the empirical preset asks about post-treatment controls.
- The replication audit checks a data availability statement against the Data
  and Code Availability Standard (DCAS v1.0) when an endorsing economics venue
  is named.
- `docs/sample-review/review/` is a small synthetic review package that Review
  Desk can open before a first review finishes.
- INSTALL documents a standalone uninstall and a macOS route to Python 3.10+
  (Python 3.13 or 3.14 from python.org, Homebrew, or uv), and accepts
  equivalent forms of the repository origin. The uninstall removes the shared
  support data only when no other Econ Review copy remains, and the
  `econ-review-setup` skill gives the same Python guidance.

### Changed

- The bundled sample review (`docs/sample-review/paper-review.pdf`) predates
  this release and is unchanged: it was produced by a model run, and no
  structured data is stored from which to re-render it. The README says which
  settings produced it.
- README (English and Chinese) drops the promise of published precision and
  recall in favour of a blind benchmark on the roadmap, since the bundled cases
  test routing rather than recall.
- Review Desk keeps the KaTeX 0.18.10 override under `rehype-katex` 7.0.1,
  which declares `katex ^0.16`; the viewer's math rendering tests pass with it.
- The managed runtime's `pip install` uses `--prefer-binary`, so a platform
  without a wheel for a dependency's newest release (such as cryptography on
  Intel macOS) gets the newest release that has one instead of a source build
  that needs a compiler, and a failed install names that likely cause.
- Optional backends: `markitdown[pdf]==0.1.7` (was 0.1.6) and
  `requests>=2.34.2,<3` for Mathpix. The core requirements, and therefore the
  managed-runtime hash, are unchanged.
- Dependabot leaves satisfied version ranges alone, groups minor and patch
  updates, and keeps `@types/node` on Node 22.
- README (English and Chinese): the sample excerpt is now comment 8 of the
  bundled sample review, the license is described as free for noncommercial use
  and source-available, and the Refine.ink comparison notes its free first
  document.
- `INSTALL.md` documents the standalone layout, verifies it with
  `--profile standalone`, and explains how to repair a pre-0.3.0 copy.

## 0.2.2 — 2026-07-15

- Made standalone installation the default route.

## 0.2.1 — 2026-07-14

- Streamlined native plugin setup and updates.

## 0.2.0 — 2026-07-14

- First native plugin release with a self-contained plugin package.
