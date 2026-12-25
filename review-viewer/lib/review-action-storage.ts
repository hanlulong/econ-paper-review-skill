import {
  generateReviewActionsPayload,
  mergeConcurrentReviewActions,
  migrateLegacyWorkspace,
  parseReviewActions,
  reconcileReviewActions,
  reviewActionMapsEqual,
  type ReviewActionEntry,
  type ReviewActionSourceManuscript,
  type ReviewActionsPayload,
} from "./review-actions.ts";
import { commitRevisionNoteDrafts } from "./revision-plan.ts";
import { parseStrictJson } from "./strict-json.ts";

export const REVIEW_ACTION_STORAGE_VERSION = 4;
const PREVIOUS_FINGERPRINT_STORAGE_VERSION = 3;
const REVIEW_ID_ONLY_STORAGE_VERSION = 2;
const LEGACY_WORKSPACE_STORAGE_VERSION = 1;

export type ReviewActionStorage = Pick<Storage, "length" | "key" | "getItem" | "setItem" | "removeItem">;
export type StoredActionRestore = {
  entries: Record<string, ReviewActionEntry>;
  warning: string;
  rereview_required_finding_ids: string[];
  /** Exact stored text behind `entries`; null when they are not yet saved for this review file. */
  stored_text: string | null;
  /** Saved text for this review file that could not be read. */
  unreadable_text?: string;
};
/** What this tab last read from, or wrote to, browser storage. */
export type StoredActionBaseline = {
  raw: string | null;
  entries: Record<string, ReviewActionEntry>;
};
export const EMPTY_ACTION_BASELINE: StoredActionBaseline = { raw: null, entries: {} };
export type KeptActionCopyReason = "other-tab" | "unreadable";
export type KeptActionCopy = { key: string; reason: string; kept_at: string; text: string };
export type BrowserReviewActionPersistenceMode = "local" | "session";
export type BrowserReviewActionSnapshot = {
  entries: Record<string, ReviewActionEntry>;
  /** True when browser storage now holds every action in `entries`. */
  persisted: boolean;
  baseline: StoredActionBaseline;
  /** Comments changed differently in two tabs at once; the other version was kept as a copy. */
  conflict_finding_ids: string[];
};

export function reviewActionStoragePrefix(reviewId: string) {
  // Encode the component so clearing review "a" cannot match review "a:b".
  return `review-desk:v${REVIEW_ACTION_STORAGE_VERSION}:${encodeURIComponent(reviewId)}:`;
}

export function reviewActionStorageKey(reviewId: string, fingerprint: string) {
  return `${reviewActionStoragePrefix(reviewId)}${fingerprint}`;
}

export function keptActionCopyPrefix(reviewId: string) {
  return `review-desk:kept:${encodeURIComponent(reviewId)}:`;
}

/**
 * The browser's storage, or an empty stand-in that refuses writes when the
 * browser blocks storage. The review then still opens, and the first decision
 * reports that it could not be saved instead of being dropped silently.
 */
export function browserActionStorage(
  open: () => ReviewActionStorage = () => window.localStorage,
): ReviewActionStorage {
  try {
    return open();
  } catch {
    return {
      length: 0,
      key: () => null,
      getItem: () => null,
      setItem: () => { throw new Error("this browser blocks local storage"); },
      removeItem: () => undefined,
    };
  }
}

function storageKeys(storage: ReviewActionStorage) {
  const keys: string[] = [];
  for (let index = 0; index < storage.length; index += 1) {
    const key = storage.key(index);
    if (key) keys.push(key);
  }
  return keys;
}

function parseStoredPayload(
  value: string,
  reviewId: string,
  fingerprint: string,
): ReviewActionsPayload {
  const parsed = parseStrictJson(value);
  if (parsed && typeof parsed === "object" && !Array.isArray(parsed) && "kind" in parsed) {
    return parseReviewActions(parsed);
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("saved browser actions are not an object");
  }
  return generateReviewActionsPayload({
    source_review_id: reviewId,
    source_review_fingerprint: fingerprint,
    entries: parsed as Record<string, ReviewActionEntry>,
  });
}

/** Read one stored snapshot of this review, or null when it cannot be read as such. */
function readStoredEntries(
  value: string,
  reviewId: string,
  fingerprint: string,
): Record<string, ReviewActionEntry> | null {
  try {
    const payload = parseStoredPayload(value, reviewId, fingerprint);
    if (payload.source_review_id !== reviewId) return null;
    return Object.fromEntries(payload.entries.map((entry) => [entry.finding_id, entry]));
  } catch {
    return null;
  }
}

/** Set a stored snapshot aside before anything replaces it. The same text is kept only once. */
export function keepStoredActionCopy(
  storage: ReviewActionStorage,
  options: { review_id: string; review_fingerprint: string; text: string; reason: KeptActionCopyReason; at?: string },
): string {
  const prefix = keptActionCopyPrefix(options.review_id);
  const taken = storageKeys(storage).filter((key) => key.startsWith(prefix));
  const existing = taken.find((key) => storage.getItem(key) === options.text);
  if (existing) return existing;
  const base = `${prefix}${encodeURIComponent(options.review_fingerprint)}:${options.reason}:${options.at || new Date().toISOString()}`;
  let key = base;
  for (let copy = 2; taken.includes(key); copy += 1) key = `${base}#${copy}`;
  storage.setItem(key, options.text);
  return key;
}

/** List the copies kept for one review, oldest first. */
export function listKeptActionCopies(storage: ReviewActionStorage, reviewId: string): KeptActionCopy[] {
  const prefix = keptActionCopyPrefix(reviewId);
  return storageKeys(storage).filter((key) => key.startsWith(prefix)).map((key) => {
    const [, reason = "", ...time] = key.slice(prefix.length).split(":");
    return { key, reason, kept_at: time.join(":").split("#", 1)[0], text: storage.getItem(key) || "" };
  }).sort((left, right) => (left.kept_at < right.kept_at ? -1 : left.kept_at > right.kept_at ? 1 : 0));
}

function joinWarnings(values: Array<string | undefined>) {
  return values.map((value) => value?.trim()).filter(Boolean).join(" ");
}

/**
 * Restore current actions without consuming an older ledger snapshot.
 *
 * When the current fingerprint has no payload yet, each comment takes its most
 * recently edited entry from the earlier rounds, matched by exact stable ID.
 * The time a snapshot was saved says nothing about the author's last edit, and
 * one round may lack a comment that an earlier round had. Every older payload
 * remains namespaced under its original fingerprint, including unmatched entries.
 */
export function restoreBrowserReviewActions(
  storage: ReviewActionStorage,
  current: { review_id: string; review_fingerprint: string; finding_ids: string[] },
): StoredActionRestore {
  const exactKey = reviewActionStorageKey(current.review_id, current.review_fingerprint);
  const currentPrefix = reviewActionStoragePrefix(current.review_id);
  try {
    const keys = storageKeys(storage);
    const archivedCurrentKeys = keys.filter((key) => key.startsWith(currentPrefix) && key !== exactKey);
    const previousPrefix = `review-desk:v${PREVIOUS_FINGERPRINT_STORAGE_VERSION}:${encodeURIComponent(current.review_id)}:`;
    const previousKeys = keys.filter((key) => key.startsWith(previousPrefix));
    const exact = storage.getItem(exactKey);
    if (exact !== null) {
      let result: ReturnType<typeof reconcileReviewActions>;
      try {
        result = reconcileReviewActions(
          parseStoredPayload(exact, current.review_id, current.review_fingerprint),
          current,
        );
        if (!result.review_id_matches) throw new Error("they belong to another review");
      } catch (error) {
        return {
          entries: {},
          rereview_required_finding_ids: [],
          stored_text: null,
          unreadable_text: exact,
          warning: `Saved browser actions could not be restored safely and were left untouched: ${error instanceof Error ? error.message : "invalid local data"}`,
        };
      }
      return {
        entries: result.entries,
        stored_text: exact,
        rereview_required_finding_ids: result.rereview_required_finding_ids,
        warning: joinWarnings([
          result.warnings.map((warning) => warning.message).join(" "),
          archivedCurrentKeys.length + previousKeys.length
            ? `${archivedCurrentKeys.length + previousKeys.length} prior ledger action snapshot${archivedCurrentKeys.length + previousKeys.length === 1 ? " remains" : "s remain"} archived in this browser under the original fingerprint${archivedCurrentKeys.length + previousKeys.length === 1 ? "" : "s"}; unmatched history has not been erased.`
            : undefined,
        ]),
      };
    }

    const priorPayloads: Array<{ payload: ReviewActionsPayload; key: string }> = [];
    const unreadableKeys: string[] = [];
    for (const key of archivedCurrentKeys) {
      const value = storage.getItem(key);
      if (!value) continue;
      try {
        priorPayloads.push({
          payload: parseStoredPayload(value, current.review_id, key.slice(currentPrefix.length)),
          key,
        });
      } catch {
        unreadableKeys.push(key);
      }
    }
    for (const key of previousKeys) {
      const value = storage.getItem(key);
      if (!value) continue;
      try {
        priorPayloads.push({
          payload: parseStoredPayload(value, current.review_id, key.slice(previousPrefix.length)),
          key,
        });
      } catch {
        unreadableKeys.push(key);
      }
    }

    const versionTwoKey = `review-desk:v${REVIEW_ID_ONLY_STORAGE_VERSION}:${current.review_id}`;
    const versionTwo = storage.getItem(versionTwoKey);
    if (versionTwo) {
      try {
        priorPayloads.push({
          // Review-ID-only storage cannot establish that its actions belong to
          // the current findings fingerprint. Treat a raw legacy map as a
          // prior round so carried actions reopen safely.
          payload: parseStoredPayload(versionTwo, current.review_id, "legacy-review-id-only"),
          key: versionTwoKey,
        });
      } catch {
        unreadableKeys.push(versionTwoKey);
      }
    }

    const latest = new Map<string, { entry: ReviewActionEntry; payload: ReviewActionsPayload }>();
    for (const { payload, key } of priorPayloads) {
      if (payload.source_review_id !== current.review_id) {
        unreadableKeys.push(key);
        continue;
      }
      for (const entry of payload.entries) {
        const known = latest.get(entry.finding_id);
        const later = known && (Date.parse(entry.updated_at) - Date.parse(known.entry.updated_at)
          || entry.events.length - known.entry.events.length);
        if (later === undefined || later > 0) latest.set(entry.finding_id, { entry, payload });
      }
    }
    if (latest.size) {
      // Reconcile each round's share separately: only a changed fingerprint reopens comments.
      const results = Array.from(new Set(Array.from(latest.values(), ({ payload }) => payload)), (payload) => (
        reconcileReviewActions({
          ...payload,
          entries: Array.from(latest.values()).filter((row) => row.payload === payload).map((row) => row.entry),
        }, current)
      ));
      const contributing = results.filter((result) => result.matched_finding_ids.length).length;
      const unmatched = results.reduce((count, result) => count + result.unmatched_entry_ids.length, 0);
      return {
        entries: Object.assign({}, ...results.map((result) => result.entries)),
        rereview_required_finding_ids: results.flatMap((result) => result.rereview_required_finding_ids),
        stored_text: null,
        warning: joinWarnings([
          contributing > 1
            ? `Actions from ${contributing} prior ledger snapshots were reconciled by exact stable finding ID, using the latest edit of each comment. Every complete prior payload remains archived in this browser under its original key, so unmatched history was not erased.`
            : "Actions from the most recent prior ledger snapshot were reconciled by exact stable finding ID. The complete prior payload remains archived in this browser under its original key, so unmatched history was not erased.",
          results.flatMap((result) => result.warnings).find((warning) => warning.code === "fingerprint_mismatch")?.message,
          unmatched ? `${unmatched} action ${unmatched === 1 ? "entry does" : "entries do"} not match an exact current finding ID.` : undefined,
          unreadableKeys.length
            ? `${unreadableKeys.length} archived action snapshot${unreadableKeys.length === 1 ? " was" : "s were"} unreadable and left untouched.`
            : undefined,
        ]),
      };
    }

    const legacyPrefix = `review-desk:v${LEGACY_WORKSPACE_STORAGE_VERSION}:${current.review_id}:`;
    const legacyKeys = keys.filter((key) => (
      key.startsWith(legacyPrefix) && /^[a-f0-9]{64}$/.test(key.slice(legacyPrefix.length))
    ));
    const exactLegacy = storage.getItem(`${legacyPrefix}${current.review_fingerprint}`);
    if (exactLegacy) {
      const entries = migrateLegacyWorkspace(parseStrictJson(exactLegacy));
      const allowed = new Set(current.finding_ids);
      return {
        stored_text: null,
        entries: Object.fromEntries(Object.entries(entries).filter(([findingId]) => allowed.has(findingId))),
        rereview_required_finding_ids: [],
        warning: joinWarnings([
          "Actions for this exact legacy ledger were migrated to the current handoff format; the legacy payload remains archived.",
          legacyKeys.length > 1
            ? "Other legacy ledgers were not merged automatically; export and import them explicitly if needed."
            : undefined,
          unreadableKeys.length
            ? `${unreadableKeys.length} archived action snapshot${unreadableKeys.length === 1 ? " was" : "s were"} unreadable and left untouched.`
            : undefined,
        ]),
      };
    }
    if (legacyKeys.length) {
      return {
        entries: {},
        rereview_required_finding_ids: [],
        stored_text: null,
        warning: "Older legacy actions exist for this review ID, but none match the current ledger fingerprint. They remain archived; export and import them explicitly to reconcile exact finding IDs.",
      };
    }
    if (unreadableKeys.length) {
      return {
        entries: {},
        rereview_required_finding_ids: [],
        stored_text: null,
        warning: `${unreadableKeys.length} archived action snapshot${unreadableKeys.length === 1 ? " could" : "s could"} not be restored safely and ${unreadableKeys.length === 1 ? "was" : "were"} left untouched.`,
      };
    }
    return { entries: {}, warning: "", rereview_required_finding_ids: [], stored_text: null };
  } catch (error) {
    return {
      entries: {},
      rereview_required_finding_ids: [],
      stored_text: null,
      warning: `Saved browser actions could not be restored safely and were left untouched: ${error instanceof Error ? error.message : "invalid local data"}`,
    };
  }
}

export function persistBrowserReviewActions(
  storage: ReviewActionStorage,
  payloadValue: ReviewActionsPayload,
): string {
  const payload = parseReviewActions(payloadValue);
  const text = JSON.stringify(payload);
  storage.setItem(reviewActionStorageKey(payload.source_review_id, payload.source_review_fingerprint), text);
  return text;
}

type SnapshotOptions = {
  persistence_mode: BrowserReviewActionPersistenceMode;
  source_review_id: string;
  source_review_fingerprint: string;
  source_manuscripts?: ReviewActionSourceManuscript[];
  entries: Readonly<Record<string, ReviewActionEntry>>;
  draft_notes?: Readonly<Record<string, string>>;
  /** What this tab last read or saved; omit only when nothing was read. */
  baseline?: StoredActionBaseline;
  at?: string;
};

/**
 * Persist one coherent action snapshot, including note text that has not yet
 * blurred into the React action ledger. The function is deliberately
 * synchronous so callers can use it from pagehide/visibilitychange without
 * leaving a final debounced write behind.
 *
 * Several tabs can hold the same review. A tab that changed nothing never
 * writes, and a tab that did change something first combines its work with what
 * the browser stores now. Text that would be lost by writing (the other side of
 * a conflict, or a snapshot this version cannot read) is copied aside first; if
 * that copy fails, nothing is written.
 *
 * The input maps are never mutated. A failed storage write throws before the
 * caller receives or adopts the committed snapshot.
 */
export function saveBrowserReviewActionSnapshot(
  storage: ReviewActionStorage,
  options: SnapshotOptions,
): BrowserReviewActionSnapshot {
  const at = options.at || new Date().toISOString();
  const baseline = options.baseline || EMPTY_ACTION_BASELINE;
  const drafts = options.draft_notes || {};
  const mine: Record<string, ReviewActionEntry> = Object.keys(drafts).length
    ? commitRevisionNoteDrafts(options.entries, drafts, at)
    : options.entries;
  if (options.persistence_mode === "session") {
    return { entries: mine, persisted: false, baseline, conflict_finding_ids: [] };
  }

  const { source_review_id: reviewId, source_review_fingerprint: fingerprint } = options;
  const raw = storage.getItem(reviewActionStorageKey(reviewId, fingerprint));
  const changedElsewhere = raw !== null && raw !== baseline.raw;
  const theirs = changedElsewhere ? readStoredEntries(raw, reviewId, fingerprint) : baseline.entries;
  const merged = changedElsewhere && theirs
    ? mergeConcurrentReviewActions(baseline.entries, mine, theirs)
    : { entries: mine, conflict_finding_ids: [] };
  const entries = reviewActionMapsEqual(merged.entries, mine) ? mine : merged.entries;
  const empty = !Object.keys(entries).length;

  // Carried-over actions that were never stored still need their first save.
  // If storage was emptied after this tab read it, an unchanged tab leaves it empty.
  const firstSave = raw === null && baseline.raw === null && !empty;
  if (!firstSave && reviewActionMapsEqual(entries, theirs || baseline.entries)) {
    return {
      entries,
      persisted: empty || (raw !== null && theirs !== null),
      baseline: theirs ? { raw, entries } : baseline,
      conflict_finding_ids: [],
    };
  }

  if (changedElsewhere && (!theirs || merged.conflict_finding_ids.length)) {
    keepStoredActionCopy(storage, {
      review_id: reviewId,
      review_fingerprint: fingerprint,
      text: raw,
      reason: theirs ? "other-tab" : "unreadable",
      at,
    });
  }
  const newestEntryTime = Object.values(entries).reduce(
    (maximum, entry) => Math.max(maximum, Date.parse(entry.updated_at)),
    Date.parse(at),
  );
  const text = persistBrowserReviewActions(storage, generateReviewActionsPayload({
    source_review_id: reviewId,
    source_review_fingerprint: fingerprint,
    source_manuscripts: options.source_manuscripts,
    exported_at: new Date(newestEntryTime).toISOString(),
    entries,
  }));
  return {
    entries,
    persisted: true,
    baseline: { raw: text, entries },
    conflict_finding_ids: merged.conflict_finding_ids,
  };
}

/**
 * Restore actions when a review is opened, and save carried-over ones once.
 *
 * Carrying a round over creates new history events. Saving them at once gives
 * every later tab and reopening the same events instead of a rival set. An
 * unreadable snapshot is copied aside here, so it can be downloaded.
 */
export function openBrowserReviewActions(
  storage: ReviewActionStorage,
  current: { review_id: string; review_fingerprint: string; finding_ids: string[] },
  options: { persistence_mode: BrowserReviewActionPersistenceMode; source_manuscripts?: ReviewActionSourceManuscript[]; at?: string },
): StoredActionRestore & { baseline: StoredActionBaseline } {
  const restored = restoreBrowserReviewActions(storage, current);
  if (restored.stored_text !== null) {
    return { ...restored, baseline: { raw: restored.stored_text, entries: restored.entries } };
  }
  let baseline: StoredActionBaseline = { raw: null, entries: restored.entries };
  let warning = restored.warning;
  try {
    if (restored.unreadable_text !== undefined) {
      keepStoredActionCopy(storage, { ...current, text: restored.unreadable_text, reason: "unreadable", at: options.at });
      warning = joinWarnings([`${warning.replace(/[.\s]*$/, "")}.`, "To keep them, open the menu and choose Download kept copies."]);
    } else {
      baseline = saveBrowserReviewActionSnapshot(storage, {
        persistence_mode: options.persistence_mode,
        source_review_id: current.review_id,
        source_review_fingerprint: current.review_fingerprint,
        source_manuscripts: options.source_manuscripts,
        entries: restored.entries,
        baseline,
        at: options.at,
      }).baseline;
    }
  } catch { /* storage is full or unavailable; the next save tries again and reports it */ }
  return { ...restored, warning, baseline };
}

/**
 * Decide how an open tab follows the others after storage changed.
 *
 * "combine": another tab saved something. "stop_saving": the saved actions were
 * cleared elsewhere while this tab still holds some. Its next save would bring
 * back notes the author just removed, whether or not they were also exported.
 * "start_over": they were cleared and this tab holds nothing.
 */
export function followSavedActions(
  storage: ReviewActionStorage,
  current: { review_id: string; review_fingerprint: string },
  tab: {
    baseline: StoredActionBaseline;
    entries: Readonly<Record<string, ReviewActionEntry>>;
    draft_notes: Readonly<Record<string, string>>;
  },
): "unchanged" | "combine" | "stop_saving" | "start_over" {
  const stored = storage.getItem(reviewActionStorageKey(current.review_id, current.review_fingerprint));
  if (stored === tab.baseline.raw) return "unchanged";
  if (stored !== null) return "combine";
  return Object.keys(tab.entries).length || Object.keys(tab.draft_notes).length ? "stop_saving" : "start_over";
}

/** Delete every browser-side action snapshot for one review, including legacy formats. */
export function clearBrowserReviewActions(storage: ReviewActionStorage, reviewId: string): number {
  const currentPrefix = reviewActionStoragePrefix(reviewId);
  const previousPrefix = `review-desk:v${PREVIOUS_FINGERPRINT_STORAGE_VERSION}:${encodeURIComponent(reviewId)}:`;
  const legacyPrefix = `review-desk:v${LEGACY_WORKSPACE_STORAGE_VERSION}:${reviewId}:`;
  const keptPrefix = keptActionCopyPrefix(reviewId);
  const exactKeys = new Set([`review-desk:v${REVIEW_ID_ONLY_STORAGE_VERSION}:${reviewId}`]);
  const keys = storageKeys(storage).filter((key) => (
    exactKeys.has(key)
    || key.startsWith(currentPrefix)
    || key.startsWith(previousPrefix)
    || key.startsWith(keptPrefix)
    // Legacy v1 stored a SHA-256 ledger fingerprint after the final colon.
    // Checking the suffix prevents review "a" from clearing review "a:b".
    || (key.startsWith(legacyPrefix) && /^[a-f0-9]{64}$/.test(key.slice(legacyPrefix.length)))
  ));
  for (const key of keys) storage.removeItem(key);
  return keys.length;
}
