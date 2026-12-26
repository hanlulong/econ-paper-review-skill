# PDF Ingestion and Verified Transcription

Use this protocol whenever a PDF is a source, including when TeX, Word, or Markdown is also supplied. A PDF has no canonical semantic Markdown representation. The generated Markdown is a navigable transcription; the original PDF and page/object renders remain authoritative for layout, equations, tables, figures, and ambiguous glyphs.

Read [pdf-backends.md](pdf-backends.md) before installing, invoking, or adding a conversion backend. Backend selection must preserve this contract and the project's commercial-license boundary.

## Contents

- [Local command](#local-command)
- [Outputs and authority](#outputs-and-authority)
- [Source preference and reconciliation](#source-preference-and-reconciliation)
- [Tables](#tables)
- [Figures](#figures)
- [Equations and symbols](#equations-and-symbols)
- [OCR and degraded cases](#ocr-and-degraded-cases)
- [Parser isolation boundary](#parser-isolation-boundary)
- [Completion gates](#completion-gates)

## Local command

`REVIEW_PYTHON` and `SKILL_ROOT` stand for the absolute paths resolved at startup. Write the paths themselves into every command: shell variables do not survive from one tool call to the next. Keep the quotes, because the managed runtime path contains a space on macOS.

Run the dependency check once:

```bash
"$REVIEW_PYTHON" "$SKILL_ROOT/scripts/pdf_ingestion.py" doctor
```

The command exits nonzero when a required Poppler command is absent or an
installed core Python distribution is missing or outside the version range in
`requirements-core.txt`. Optional Docling, MarkItDown, and Mathpix-adapter
dependencies are reported as `compatible`, `unavailable`, or `unsupported`
against their separate manifests; an optional mismatch does not fail the core
doctor but cannot be selected as an available backend. If the check reports a
missing Python package, first make sure the command ran with `REVIEW_PYTHON`;
then offer the repair path in `SKILL.md`. Do not install packages into another
Python by hand.

For a PDF-only manuscript, create the source package before reconstruction. The
second argument is the package folder, `review/supporting`, not `review`. Settle
the `review_id` first, because the package stores it and a new one means
ingesting again:

```bash
"$REVIEW_PYTHON" "$SKILL_ROOT/scripts/pdf_ingestion.py" ingest manuscript.pdf review/supporting \
  --review-id REVIEW-ID --source-id SRC-01 --ocr auto
```

Local OCR defaults to Tesseract's `eng` language data. For another installed
language or a multilingual manuscript, pass a safe plus-separated list such as
`--ocr-language eng+fra`; the exact value becomes part of the pipeline
fingerprint. This option changes prose OCR only and never promotes mathematical
or exhibit transcription. The doctor lists the installed languages. A requested
language that is not installed stops the ingestion with advice on how to get it.

A Chinese, Japanese, or Korean paper needs no OCR when its PDF has a sound text
layer. For a scan, use `chi_sim+eng` (simplified Chinese), `chi_tra+eng`
(traditional Chinese), `jpn+eng`, or `kor+eng`. A manuscript that is mostly in
Arabic, Hebrew, or another script written from right to left is not supported,
and the ingestion stops.

This writes `review/supporting/evidence/pdf-ingestion/SRC-01/` atomically. Each PDF source receives a separate default directory and source-qualified block, object, and anchor IDs. Use `--role appendix` or `--role supplement` for additional sources; the default role is `manuscript`. Rerunning is idempotent only when the source hash, review/source identity, role, extraction configuration, requested proposal state, complete toolchain fingerprint, and object-detector source contract match. Thus a classifier implementation change cannot silently reuse stale candidate crops. A changed or invalid existing package requires `--force`. Ingestion packages of v0.1 to v0.3 remain independently verifiable under their recorded fingerprint rules. Validate a package with:

```bash
"$REVIEW_PYTHON" "$SKILL_ROOT/scripts/pdf_ingestion.py" check review/supporting/evidence/pdf-ingestion/SRC-01
```

The managed runtime holds the core packages. The optional Docling, MarkItDown,
and Mathpix packages must be installed into that same runtime from the
corresponding `requirements-*.txt` manifest, and only when the user asks. Both `ingest` and `check` repeat the core version check before
processing a package, and explicit optional modes fail closed when their
installed version is outside the declared contract. `auto` records an
unsupported Docling installation as
unavailable rather than running it.

The core evidence path is local. With the default `--semantic-backend auto`, Docling runs only when its command and model artifacts are locally available; otherwise ingestion records a bounded warning and continues. Use `--semantic-backend none` for a strict Poppler/pdfplumber/Tesseract-only run. When an authenticated TeX or structured Markdown source already supplies the semantic reading surface, normally use `none` and retain the PDF pipeline for page renders, visual authority, and object reconciliation; request a semantic proposal only when reading order, object discovery, or transcription alarms justify its extra cost. For PDF-only manuscripts, keep `auto` unless a validated cached ingestion already matches the exact source hash and pipeline fingerprint. Model downloads are disabled unless `--allow-model-downloads` is supplied.

The only implemented external path is the optional Mathpix premium proposal. It requires all of `--mathpix`, `--authorize-external-upload mathpix`, and `--accept-mathpix-retention`, plus `MATHPIX_APP_ID` and `MATHPIX_APP_KEY` in the process environment. The service receives the complete PDF. Do not use it for a confidential manuscript unless the user has authority to upload it and the deployment's provider agreement, retention policy, and data-processing terms have been reviewed. No credentials are written into the package.

## Outputs and authority

- `source/original.pdf`: private read-only copy with the original SHA-256.
- `manuscript.md`: paper-order reading surface with stable block markers, PDF pages, bounding boxes, methods, and character spans.
- `pages/page-NNNN.native.txt`: the preserved native text-layer alternative, including an explicit empty file when no native text exists.
- `pages/page-NNNN.ocr.txt`: the preserved local-OCR alternative when OCR was attempted. `ingestion.json` identifies which alternative drives canonical Markdown.
- `renders/page-NNNN.png`: complete page render for visual authority.
- `objects/tables/`: rendered crops plus candidate Markdown and CSV grids when a rectangular grid is recovered.
- `objects/figures/`: caption-driven crops that preserve vector and composite figures through rendering.
- `objects/equations/`: rendered crops plus raw glyph candidates; generic PDF text is never labeled verified LaTeX.
- `ingestion.json`: hashes, tool versions, the current candidate-detector source digest, per-page methods and warnings, typed blocks/objects, symbol occurrences, and quality state.
- `source-manifest.generated.json`: a valid single-source manifest that can seed or be merged into `review/supporting/evidence/source-manifest.json` after checking source-ID and anchor-ID uniqueness. A current ingestion creates one typed anchor for every canonical block and exactly one `scope` anchor over the complete authenticated Markdown extraction. The package checker re-derives every block anchor's kind, span, and hash and binds the scope anchor to the source ID, full character range, and Markdown SHA-256. Older block-only generated manifests remain package-verifiable for compatibility, but they do not provide the source-wide anchor required by a new full-review coverage contract; rerun the same ingestion with `--force` before merging such a source into a new review.
- `reconciliation/page-packets.json`: a deterministic routing manifest linking each page render and adjacent-page context to selected/native/OCR text, stable blocks, object crops, normalized backend candidates, and material disagreement signals. It contains no adjudication decision and cannot rewrite canonical Markdown.
- `proposals/docling/`: optional local Markdown, structured JSON, referenced images, and a sanitized run log. The proposal is attempted by `--semantic-backend auto` when locally available or required by `--semantic-backend docling`.
- `proposals/markitdown.md`: optional local Markdown written only when `--markitdown-proposal` is explicitly requested and the installed command satisfies `requirements-markitdown.txt`.
- `proposals/mathpix/`: optional hosted Mathpix Markdown, line-level JSON, and a deletion receipt. It is created only under the explicit external-upload gate above.

Every proposal records its engine, version, input hash, artifact hashes, processing mode, and warnings in `ingestion.json`. Proposal files are immutable comparison surfaces. They never change canonical Markdown, stable anchors, or evidence authority automatically.

### Quoting and locating text from a PDF

Each layout block has its own anchor, and in a double-spaced manuscript a block is often one line. To quote a sentence that runs over several blocks or onto the next page, add one anchor to the source manifest whose span runs from the first character of the sentence to its last. The generated comment markers inside that span, and running heads between two pages, are not part of the paper: leave them out of the quotation. The validator ignores them, together with line breaks, when it compares the quotation with the anchor, and it accepts a word split at the end of a line written as one word (`employ-` / `ment` as `employment`). Do not skip or change any other text inside the span; if a footnote or a table stands between the two halves, use two evidence records.

An anchor that lies inside one block is stricter: a `verbatim` quotation of it must keep the line breaks of `manuscript.md` (write them as `\n` in JSON; the report joins the lines again). To write such a passage as running text, label it `normalized_transcription`.

Generated block anchors state only the page. Give an anchor you add a locator that also says where on the page the text stands, such as `PDF p. 12, Section 4.1, paragraph 2`. Always count the pages of the PDF file, not the numbers that a journal prints on them: the validator compares the page with the markers around the text, and the comment heading shows it as `PDF p. 12`. A finding's section, paragraph, page or equation is compared with the anchor locator only where that locator states the same field, and it must not contradict it.

The page packets define a strict decision vocabulary for a later human or agent pass. Agreement among converters is useful triage but is not visual verification. Only a decision that records direct render comparison may support an exact quotation or a change to a load-bearing equation, table cell, symbol, sign, value, or label. Preserve `bounded` wherever the render or source does not resolve the conflict.

Persist inspected scope in a separate `reconciliation-decisions.json` that
conforms to `assets/pdf-reconciliation-decisions.schema.json`. Validate it with:

```bash
"$REVIEW_PYTHON" "$SKILL_ROOT/scripts/pdf_reconciliation.py" \
  review/supporting/evidence/pdf-ingestion/SRC-01 \
  review/supporting/evidence/pdf-ingestion/SRC-01/reconciliation-decisions.json
```

Each decision must identify its block or object, page, exact evidence hashes,
transcription and alternatives, unreadable regions, verifier/model provenance,
and a concrete render-comparison note. `model_adjudicated` remains a proposal;
`render_verified` requires the page render and, for an object, its crop hash.
The ledger verifies only its declared scope and never rewrites canonical Markdown.

Do not list the source PDF or complete page renders in the author-facing review document manifest. The local Review Desk may consume the generated Markdown and selected audit crops, but a public build must never bundle manuscript-derived assets without explicit publication authorization.

## Source preference and reconciliation

Use the richest source without weakening visual verification:

1. When TeX or structured Markdown exists, use it for semantic structure, equations, and tables, align it to PDF pages, and keep the PDF renders as visual authority.
2. For a born-digital PDF with usable Unicode, use native prose blocks but verify every load-bearing formula, symbol, table, and figure against its render.
3. For missing or damaged text layers, use local OCR for prose only. Preserve the native alternative and warnings; keep tables and equations image-backed.
4. Use Docling, MarkItDown, Mathpix, or an LLM-assisted reading to locate likely structure and transcription disagreements, not to settle them.
5. If extraction and the rendered page conflict, the visible page controls what the paper actually communicates. Resolve the conflict against the render or structured source, or mark the object bounded.

Never normalize mathematical text with NFKC. It can collapse distinctions among symbols, superscripts, compatibility glyphs, and formatting. The ingester preserves raw UTF-8 block content and records Unicode codepoints and warnings.

Poppler can emit XML 1.0-forbidden control characters in its bounding-box XHTML when a PDF font has a damaged or missing Unicode map. The ingester removes only those forbidden characters from the temporary XML parser input so that layout parsing can continue. `ingestion.json.parser_repairs` records the exact count, affected codepoints, raw XHTML hash, parser-input hash, and repair policy. A nonzero count is also disclosed in the quality warnings. This repair does not normalize, guess, or replace a mathematical symbol; the copied PDF and rendered page remain authoritative, and any affected transcription still requires visual verification. The symbols themselves are often real ones, such as a minus sign or ε in an older math font, so the sentence in `manuscript.md` reads as if they were never printed. `unreadable_glyphs` in the page record therefore keeps every affected line with a box (□) where each symbol stood, its block, and the symbol its font suggests when the font is known. That suggestion is a hint, not a reading: confirm it on the render. Read that record or the render before calling notation undefined or a formula wrong.

The canonical page transcription keeps Poppler's block order. It does not
impose a global top-to-bottom/left-to-right sort, because that interleaves
lines from two-column papers. Poppler itself interleaves them when the lines
are widely spaced; the ingester then puts the left column before the right one.
It moves nothing in a one-column paper, or directly above or below the caption
of a table that spans both columns, where two columns of text can be the cells
of a table. A note or source line, or one such as `* p < .1`, ends the table,
and the text below it is put in order. When the order of such a page may still
be wrong, the page record usually carries a warning: read that page from its
render. Columns that stand very close together can be mixed without a warning,
so read a passage that makes no sense from the render as well. A wide table
without a caption can pass for two columns of text, so read its rows from the
render too. Geometry-sensitive table and figure operations sort locally for
their own purpose without changing reading order.

## Tables

Table detection is a candidate generator, not verification. The module attempts geometry-based grid extraction and also creates a caption-driven crop when no grid is recovered. A grid with almost no text is taken for a plot frame unless the closest caption is a table caption; it is left out, and a quality warning names the page. For every table:

- inspect the complete crop or page render;
- recover multi-level headers, spanners, panels, row labels, notes, units, and continuation pages;
- compare every reported cell with the render before quoting it;
- do not infer that an extraction blank is a manuscript blank;
- omit CSV as an authoritative representation when the table is nonrectangular;
- link the verified table audit to the ingestion object and source anchor.
- settle its row in `coverage.json.source_inventory`. `bounded` in `ingestion.json` means that the program could not read the table, not that you cannot. When your table audit inspected the crop and matched it to the exhibit, mark the row `covered`. Mark a sentence or a plot that was taken for a table `false_positive` and say so in `reason`.

If detection misses a table, add a manual render crop and audit record; never conclude that the paper has no tables from the candidate inventory alone.

## Figures

Caption-driven crops are deliberately inclusive because many economics figures are vector drawings rather than embedded raster images. Inspect and, when necessary, replace the automatic region with a manual crop that contains every panel, axis, legend, note, and caption. The full page render remains available to resolve crop boundaries and nearby references.

Settle the figure's row in `coverage.json.source_inventory` as for a table: `covered` when your figure audit read the crop and matched it to the figure, `false_positive` with a `reason` when it is not a figure.

Do not infer `no figures` from `pdfimages`: vector figures often have no extractable image object. Confirm absence from all rendered pages.

## Equations and symbols

Generic PDF extraction cannot guarantee correct mathematical semantics, especially when fonts lack Unicode maps. An equation number at the right margin is joined to the equation beside it, and `transcription.equation_number` records it; a page warning lists each number for which no equation was found, so read those from the render. For each load-bearing equation:

- use TeX source when supplied and compare the compiled form with the PDF;
- otherwise inspect the saved equation crop and treat `raw_unicode` only as a search/navigation candidate;
- manually record a transcription only after checking subscripts, superscripts, accents, brackets, operators, equation numbers, line breaks, and signs;
- keep unresolved formulas `bounded`; do not quote or derive from corrupted text. An equation that you did read on the render may be `covered` in `coverage.json.source_inventory`: give it an equation coverage unit and write the equation as you read it in `reason`;
- reconcile the symbol inventory with the later term/variable map. Operators, accents and digits need no row. For every other emitted symbol candidate, retain its codepoints and block-derived occurrence anchors, then adjudicate it as a mapped term, standard unambiguous notation, prose noise, extraction artifact, or non-load-bearing notation with a paper-specific reason. Mapped terms record first-use and definition anchors, domain, units, normalization, and every material reuse; an actually undefined term records a scope-anchored checked absence rather than a fabricated definition. The symbol inventory holds single characters only: add a candidate for every economic term, abbreviation and multi-character variable name that the map needs, with an empty `codepoints` list and the anchors where it occurs.

Pay special attention to Latin/Greek lookalikes, `l/1`, `O/0`, `v/ν`, minus/hyphen, multiplication/letter x, primes, accents, and missing superscripts or subscripts. A machine confidence value never authorizes a quotation.

## OCR and degraded cases

`--ocr auto` replaces the native text of a page with local Tesseract text only when the native text is sparse or more than a fifth of its characters are unreadable. When OCR is selected, its preserved text—not the damaged native blocks—drives canonical Markdown, while both alternatives remain hashed in the package. Tables, figures and equations found on such a page point to the page's single block. OCR-derived prose is low-confidence until checked against the page. OCR does not make equation, symbol, or table transcription complete.

A page with a few replacement characters or private-use glyphs keeps its native
text. When Tesseract is available, its reading is saved beside the native text,
and the page warning shows both readings of each affected line. The pieces of tall
brackets and braces (U+F8E5 to U+F8FE) are drawn correctly and are not counted.
Symbols that Poppler drops from the text layer count toward that fifth, but a few
of them do not start OCR; they are recorded in `unreadable_glyphs`. All of these
require render verification even when OCR appears cleaner.

Three page warnings are typical of Chinese, Japanese, and Korean PDFs:

- The fonts do not say which characters they print. The text layer is nonsense,
  so it is not used, and the page is read by OCR or marked as `bounded`.
- The page is printed in a script that the OCR language cannot read. The OCR text
  is not used. Run the ingestion again with the language that the warning names.
- Characters are missing because Poppler has no data for a font. This is common
  with Japanese LaTeX papers, even when the font is embedded. The characters are
  absent from the page render too, so neither OCR nor a look at the render finds
  them. Install `poppler-data` and run the ingestion again. If most pages are
  affected, the ingestion stops.

Margin line numbers, as in a manuscript under submission, are left out of
`manuscript.md` so that sentences read through. Each page record lists them in
`margin_line_numbers` with their height on the page; use them when the reader
would look for a line number.

The preflight also uses `pypdf` only as a non-executing structural inspector. Encryption fails closed. Document JavaScript, open/additional actions, annotation actions, forms, portfolios, and embedded files are recorded as warnings; no action runs and no attachment is opened. Repeated page-level and annotation-action findings are grouped by type with sorted page ranges, while document-level OpenAction remains a distinct warning.

Docling is a non-authoritative local proposal. `auto` may use cached models; `docling` fails closed when the backend cannot run. `--allow-model-downloads` authorizes downloading model artifacts, not uploading the manuscript. Formula enrichment is disabled by default because it can be slow and model-generated; `--docling-formulas` does not waive render verification.

MarkItDown is never invoked by default. Its proposal is a convenience comparison, not a fallback completion gate, verified quotation source, equation transcription, or table authority.

Mathpix is never invoked by default. The adapter uploads the complete PDF, retrieves Mathpix Markdown and line data, and requests deletion in a `finally` path. Ingestion fails if deletion cannot be confirmed. A completed package records the provider request ID; retain any request ID shown in a failed-job error for operator follow-up. Provider documentation allows retention windows and short-lived caches that a successful delete response may not erase instantly. Treat the output as a proposal and independently verify it against the render. Do not use Mathpix output to train or develop a competing conversion model without written permission and legal review.

A review agent may inspect saved page images using the user's active model subscription when that processing is within the authorized environment. This is visual adjudication, not a second canonical converter: record which pages and objects were inspected, retain the render-backed result or boundary, and never infer that a subscription grants permission to send a confidential manuscript to an unrelated API.

Use the following states honestly:

- `ready_for_review`: all pages were rendered and have native/OCR text or an explicit page record; visual object verification is still required.
- `bounded`: one or more pages or mathematical objects cannot be transcribed safely; the review may continue only within the recorded boundary.
- `failed`: the source, resource limits, extraction, rendering, package validation, or atomic commit failed.

Page geometry follows the displayed orientation. A page with `/Rotate 90` or `/Rotate 270` (for example a `pdflscape` landscape table) is recorded with its width and height swapped, matching both the Poppler word coordinates and the page render, and the page carries a rotation warning. Text that runs past the page edge, such as an overfull regression table, is kept in the reading surface with its box clipped to the page, and the page warns that the exhibit is probably cut off in the PDF itself; treat that as a layout finding after checking the render. Text that lies wholly outside the page is excluded with a warning, because readers of the PDF cannot see it. Table and figure crops start from the caption, so a crop can miss columns beside the caption block (as on a landscape table) or, when the caption sits below the table, the table body itself; before quoting or judging an exhibit, compare its crop with the full page render and read the page render when the crop is incomplete.

Encrypted PDFs, malformed page counts, unsafe paths, excessive page/file limits, missing required tools, hash failures, and broken character spans fail closed. To avoid accidental disk and memory exhaustion from render expansion, ingestion defaults to at most 500 pages and 250 MB; an operator may raise those limits explicitly up to the 2,000-page and 1 GB hard caps. Embedded JavaScript, forms, attachments, and actions are never executed.

## Parser isolation boundary

A PDF is attacker-controlled input to native and model-heavy parsers. Byte,
page, file-count, response-size, and timeout limits reduce exposure; they do not
make Poppler, pypdf, pdfplumber, Pillow, Tesseract, Docling, or their transitive
libraries memory-safe or eliminate parser vulnerabilities. Keep these tools
patched and do not describe the Python preflight as a security sandbox.

Local use inherits the security boundary of the user's machine and installed
tools. A hosted service should run ingestion in an ephemeral, least-privilege
worker with no manuscript-derived network egress, strict CPU/memory/disk/process
limits, a read-only runtime, isolated temporary storage, and deletion after the
declared retention window. Put separately authorized remote proposals behind a
distinct egress-capable broker so the default parser worker remains offline.

## Completion gates

Before reconstruction or finalization:

1. `pdf_ingestion.py check` passes.
2. The declared PDF page count equals the page, text, and render inventories.
3. Every table and figure visible in the rendered manuscript is represented in the relevant audit, even if automatic detection missed it.
4. Every load-bearing equation and ambiguous symbol has render-backed verification or an explicit boundary.
5. Quotations resolve to Markdown spans whose markers map back to PDF page and bounding box.
6. The generated source-manifest fragment has been merged without duplicate IDs and the normal trust-spine validation passes. For a new full review, confirm that each in-scope PDF source contributes exactly one authenticated `scope` anchor; acceptance of an older block-only ingestion package is a compatibility decision, not evidence of source-wide coverage.

The package check recomputes hashes for the original PDF, canonical Markdown, selected/native/OCR page text, every page render, every object crop, candidate table Markdown/CSV, and every declared proposal artifact. It also decodes every declared render and crop, checks page-pixel geometry against the declared DPI, verifies crop dimensions do not exceed their source page, and validates page order, source-qualified and unique IDs, page/bounding-box references, block spans, symbol references, object-to-block links, proposal input hashes and processing declarations, reconciliation counts, quality flags, and the generated source-manifest fragment. For a remote proposal it additionally checks that explicit authorization and confirmed deletion were recorded and that credential fields were not persisted.

Passing ingestion means the extraction package is internally intact. It does not mean that automatic Markdown, table grids, formulas, or symbols are substantively correct; that requires the separate reconstruction, exhibit, technical, and verification passes.
