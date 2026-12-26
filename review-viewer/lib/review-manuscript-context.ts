export type ReviewTextAnchor = {
  id: string;
  start_char: number | null;
  end_char: number | null;
  content_sha256: string;
};

/** Source text plus the positions of characters that JavaScript stores as two units. */
export type ManuscriptText = { text: string; astral: readonly number[] };

export type LoadedManuscripts = {
  bySource: Readonly<Record<string, ManuscriptText>>;
  primaryId: string | null;
  notice: string;
};

export const NO_MANUSCRIPTS: LoadedManuscripts = { bySource: {}, primaryId: null, notice: "" };

/**
 * Index one source text. Review packages count characters (code points), while
 * JavaScript strings count UTF-16 units, so every character above U+FFFF, such
 * as a mathematical italic beta, would shift all later passages by one.
 */
export function prepareManuscriptText(text: string): ManuscriptText {
  const astral: number[] = [];
  for (let index = 0, character = 0; index < text.length; index += 1, character += 1) {
    if (text.codePointAt(index)! > 0xffff) {
      astral.push(character);
      index += 1;
    }
  }
  return { text, astral };
}

function utf16Offset(manuscript: ManuscriptText, character: number): number {
  let low = 0;
  let high = manuscript.astral.length;
  while (low < high) {
    const middle = (low + high) >>> 1;
    if (manuscript.astral[middle] < character) low = middle + 1;
    else high = middle;
  }
  return character + low;
}

/** Read every selected source text. One unreadable text costs only its own context, never the review. */
export async function loadManuscriptTexts(
  selection: { paths: ReadonlyMap<string, string>; primaryId: string | null; notice: string },
  read: (path: string) => Promise<string>,
): Promise<LoadedManuscripts> {
  const bySource: Record<string, ManuscriptText> = {};
  let notice = selection.notice;
  await Promise.all(Array.from(selection.paths, async ([sourceId, path]) => {
    try {
      const text = await read(path);
      if (text) bySource[sourceId] = prepareManuscriptText(text);
    } catch {
      notice = `The text file ${path.split("/").at(-1)} could not be read, so passages from it are not shown. The comments and their quoted evidence are complete.`;
    }
  }));
  return { bySource, primaryId: selection.primaryId && bySource[selection.primaryId] ? selection.primaryId : null, notice };
}

export type ManuscriptExcerpt = {
  before: string;
  highlight: string;
  after: string;
  message: string;
  exact: boolean;
};

export function sourceAnchorPageLabel(locator: string): string | null {
  const page = locator.match(/\b(?:PDF\s+)?p(?:age)?\.?\s*(\d+)\b/i)?.[1];
  return page ? `p. ${page}` : null;
}

const INTERNAL_LOCATOR_TOKEN = /(?:\b(?:SRC-\d+(?:-PDF-B\d+)?|ANC-\d+|PDF-B\d+)\b|\bbbox\b|\b(?:block|block_id|anchor_id|source_id)\s*[:=]\s*\S+|\bblock\s+id\s*[:=]\s*\S+|\b(?:extraction_method|parser_method|ocr_method)\s*[:=]\s*\S+|\bmethod\s*[:=]\s*(?:pdf_text_layer|ocr|tesseract|poppler|mathpix)\b|\bsha(?:-?256)?\s*[:=]\s*[0-9a-f]{32,64}\b|\bpage\s*=\s*\d+\b|<!--|-->)/i;

/** Return only a location that helps a reader navigate the manuscript. */
export function readerFacingSourceAnchorLocation(locator: string): string {
  const page = sourceAnchorPageLabel(locator);
  if (page) return page;
  const normalized = locator.replace(/\s+/g, " ").trim();
  return normalized && !INTERNAL_LOCATOR_TOKEN.test(normalized)
    ? normalized
    : "Manuscript location";
}

export function conciseSourceAnchorLabel(index: number, locator: string): string {
  const location = readerFacingSourceAnchorLocation(locator);
  return location === "Manuscript location"
    ? `Source ${index + 1}`
    : `Source ${index + 1} · ${location}`;
}

/** Remove ingestion-only HTML comments, including fragments at slice edges. */
export function stripGeneratedAnchorComments(value: string): string {
  let cleaned = value.replace(/<!--[\s\S]*?-->/g, "");
  const partialClose = cleaned.indexOf("-->");
  if (partialClose >= 0 && partialClose < 500 && !cleaned.slice(0, partialClose).includes("<!--")) {
    cleaned = cleaned.slice(partialClose + 3);
  }
  const partialOpen = cleaned.lastIndexOf("<!--");
  if (partialOpen >= 0 && !cleaned.slice(partialOpen).includes("-->")) cleaned = cleaned.slice(0, partialOpen);
  return cleaned.replace(/\n{3,}/g, "\n\n");
}

const WORD_CHARACTER = /[\p{L}\p{N}\p{M}_]/u;

function isWordCharacter(value: string | undefined): boolean {
  return Boolean(value && WORD_CHARACTER.test(value));
}

function isLowSurrogate(unit: number): boolean {
  return unit >= 0xdc00 && unit <= 0xdfff;
}

/** Move a bounded slice inward only when it would begin or end inside a word. */
export function alignContextToWordBoundaries(manuscript: string, start: number, end: number): [number, number] {
  let alignedStart = Math.max(0, Math.min(manuscript.length, start));
  let alignedEnd = Math.max(alignedStart, Math.min(manuscript.length, end));
  if (
    alignedStart > 0 && alignedStart < manuscript.length
    && isWordCharacter(manuscript[alignedStart - 1]) && isWordCharacter(manuscript[alignedStart])
  ) {
    while (alignedStart < alignedEnd && isWordCharacter(manuscript[alignedStart])) alignedStart += 1;
  }
  if (
    alignedEnd > alignedStart && alignedEnd < manuscript.length
    && isWordCharacter(manuscript[alignedEnd - 1]) && isWordCharacter(manuscript[alignedEnd])
  ) {
    while (alignedEnd > alignedStart && isWordCharacter(manuscript[alignedEnd - 1])) alignedEnd -= 1;
  }
  // Never begin or end between the two halves of one character.
  if (isLowSurrogate(manuscript.charCodeAt(alignedStart))) alignedStart += 1;
  if (alignedEnd > alignedStart && isLowSurrogate(manuscript.charCodeAt(alignedEnd))) alignedEnd -= 1;
  return [alignedStart, Math.max(alignedStart, alignedEnd)];
}

/** Resolve one manifest anchor without falling through to an unrelated passage. */
export function exactAnchorExcerpt(
  source: string | ManuscriptText,
  anchor: ReviewTextAnchor,
  hashText: (value: string) => string,
  contextBefore = 700,
  contextAfter = 1900,
): ManuscriptExcerpt {
  const message = (value: string): ManuscriptExcerpt => ({ before: "", highlight: "", after: "", message: value, exact: false });
  if (anchor.start_char === null || anchor.end_char === null) {
    return message("This source passage does not declare a text span. Use the checked evidence and its manuscript location.");
  }
  const prepared = typeof source === "string" ? prepareManuscriptText(source) : source;
  const manuscript = prepared.text;
  const start = utf16Offset(prepared, anchor.start_char);
  const end = utf16Offset(prepared, anchor.end_char);
  if (start < 0 || end < start || end > manuscript.length || hashText(manuscript.slice(start, end)) !== anchor.content_sha256) {
    return message("This source passage did not match the loaded manuscript text and was not highlighted. Use the checked evidence and verify the review package.");
  }
  const [beforeStart] = alignContextToWordBoundaries(manuscript, Math.max(0, start - contextBefore), start);
  const [, afterEnd] = alignContextToWordBoundaries(manuscript, end, Math.min(manuscript.length, end + contextAfter));
  return {
    before: stripGeneratedAnchorComments(manuscript.slice(beforeStart, start)),
    highlight: manuscript.slice(start, end),
    after: stripGeneratedAnchorComments(manuscript.slice(end, afterEnd)),
    message: "",
    exact: true,
  };
}
