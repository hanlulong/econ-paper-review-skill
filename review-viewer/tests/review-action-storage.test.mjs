import assert from "node:assert/strict";
import test from "node:test";

import {
  browserActionStorage,
  clearBrowserReviewActions,
  EMPTY_ACTION_BASELINE,
  followSavedActions,
  listKeptActionCopies,
  openBrowserReviewActions,
  persistBrowserReviewActions,
  restoreBrowserReviewActions,
  reviewActionStorageKey,
  saveBrowserReviewActionSnapshot,
} from "../lib/review-action-storage.ts";
import { generateReviewActionsPayload, recordAuthorAction, updateReviewAction } from "../lib/review-actions.ts";

class MemoryStorage {
  values = new Map();
  get length() { return this.values.size; }
  key(index) { return Array.from(this.values.keys())[index] ?? null; }
  getItem(key) { return this.values.get(key) ?? null; }
  setItem(key, value) { this.values.set(key, value); }
  removeItem(key) { this.values.delete(key); }
}

function action(findingId, note, at) {
  return updateReviewAction(undefined, findingId, { response_note: note }, at);
}

test("changed-ledger restore preserves the complete prior-fingerprint payload", () => {
  const storage = new MemoryStorage();
  const carried = updateReviewAction(
    action("KEEP-01", "Implemented in Section 2.", "2026-07-12T11:00:00Z"),
    "KEEP-01",
    { disposition: "ready_for_recheck", user_priority: "P0", reviewed: true },
    "2026-07-12T11:15:00Z",
  );
  const prior = generateReviewActionsPayload({
    source_review_id: "review-1",
    source_review_fingerprint: "old-ledger",
    exported_at: "2026-07-12T12:00:00Z",
    entries: [
      carried,
      action("OLD-02", "This prior finding no longer has a current ID.", "2026-07-12T11:30:00Z"),
    ],
  });
  persistBrowserReviewActions(storage, prior);
  const archivedBefore = storage.getItem(reviewActionStorageKey("review-1", "old-ledger"));

  const restored = restoreBrowserReviewActions(storage, {
    review_id: "review-1",
    review_fingerprint: "new-ledger",
    finding_ids: ["KEEP-01", "NEW-03"],
  });
  assert.deepEqual(Object.keys(restored.entries), ["KEEP-01"]);
  assert.equal(restored.entries["KEEP-01"].disposition, "open");
  assert.equal(restored.entries["KEEP-01"].reviewed, false);
  assert.equal(restored.entries["KEEP-01"].user_priority, "P0");
  assert.equal(restored.entries["KEEP-01"].response_note, "Implemented in Section 2.");
  assert.deepEqual(restored.rereview_required_finding_ids, ["KEEP-01"]);
  assert.match(restored.warning, /Nothing saved with the other rounds was deleted/);
  assert.match(restored.warning, /1 comment with saved notes or decisions is not in this round of the review/);
  assert.match(restored.warning, /comments must be reviewed again/i);
  assert.equal(storage.getItem(reviewActionStorageKey("review-1", "old-ledger")), archivedBefore, "automatic rollover must not rewrite the archived prior round");

  const current = generateReviewActionsPayload({
    source_review_id: "review-1",
    source_review_fingerprint: "new-ledger",
    exported_at: restored.entries["KEEP-01"].updated_at,
    entries: restored.entries,
  });
  persistBrowserReviewActions(storage, current);

  const archivedText = storage.getItem(reviewActionStorageKey("review-1", "old-ledger"));
  assert.ok(archivedText);
  assert.match(archivedText, /OLD-02/);
  assert.ok(storage.getItem(reviewActionStorageKey("review-1", "new-ledger")));
});

test("clears current and legacy snapshots for only the requested review", () => {
  const storage = new MemoryStorage();
  storage.setItem("review-desk:v4:review-1:a", "{}");
  storage.setItem("review-desk:v3:review-1:a", "{}");
  storage.setItem("review-desk:v2:review-1", "{}");
  storage.setItem(`review-desk:v1:review-1:${"a".repeat(64)}`, "{}");
  storage.setItem("review-desk:v3:review-2:a", "{}");
  assert.equal(clearBrowserReviewActions(storage, "review-1"), 4);
  assert.equal(storage.length, 1);
  assert.ok(storage.getItem("review-desk:v3:review-2:a"));
});

test("v3 fingerprint snapshots migrate by exact finding ID into v4 storage", () => {
  const storage = new MemoryStorage();
  const prior = generateReviewActionsPayload({
    source_review_id: "review-3",
    source_review_fingerprint: "prior-ledger",
    exported_at: "2026-07-12T12:00:00Z",
    entries: [action("ITEM-01", "Keep this note.", "2026-07-12T11:00:00Z")],
  });
  const v3Payload = {
    ...prior,
    schema_version: "0.3",
    entries: prior.entries.map((entry) => ({
      finding_id: entry.finding_id,
      disposition: entry.disposition,
      response_note: entry.response_note,
      changed_locations: entry.changed_locations,
      updated_at: entry.updated_at,
      status_history: entry.status_history,
      events: entry.events,
    })),
  };
  storage.setItem("review-desk:v3:review-3:prior-ledger", JSON.stringify(v3Payload));
  const restored = restoreBrowserReviewActions(storage, {
    review_id: "review-3",
    review_fingerprint: "current-ledger",
    finding_ids: ["ITEM-01"],
  });
  assert.equal(restored.entries["ITEM-01"].response_note, "Keep this note.");
  assert.equal(restored.entries["ITEM-01"].user_priority, null);
  assert.equal(restored.entries["ITEM-01"].reviewed, false);
  assert.deepEqual(restored.rereview_required_finding_ids, ["ITEM-01"]);
  assert.match(restored.warning, /comments have changed since these decisions were made/);
  assert.ok(storage.getItem("review-desk:v3:review-3:prior-ledger"), "migration must not delete archived v3 data");
});

test("storage keys isolate review IDs that contain delimiter characters", () => {
  const storage = new MemoryStorage();
  storage.setItem(reviewActionStorageKey("review", "ledger-a"), "{}");
  storage.setItem(reviewActionStorageKey("review:variant", "ledger-b"), "{}");
  assert.match(reviewActionStorageKey("review:variant", "ledger-b"), /review%3Avariant/);
  assert.equal(clearBrowserReviewActions(storage, "review"), 1);
  assert.ok(storage.getItem(reviewActionStorageKey("review:variant", "ledger-b")));
});

test("an exact current-fingerprint payload wins while older snapshots remain visible", () => {
  const storage = new MemoryStorage();
  persistBrowserReviewActions(storage, generateReviewActionsPayload({
    source_review_id: "review-2",
    source_review_fingerprint: "prior",
    exported_at: "2026-07-12T10:00:00Z",
    entries: [action("ITEM-01", "Prior note", "2026-07-12T09:00:00Z")],
  }));
  const currentAction = updateReviewAction(
    action("ITEM-01", "Current note", "2026-07-12T11:00:00Z"),
    "ITEM-01",
    { disposition: "ready_for_recheck", user_priority: "P1", reviewed: true },
    "2026-07-12T11:30:00Z",
  );
  persistBrowserReviewActions(storage, generateReviewActionsPayload({
    source_review_id: "review-2",
    source_review_fingerprint: "current",
    exported_at: "2026-07-12T12:00:00Z",
    entries: [currentAction],
  }));

  const restored = restoreBrowserReviewActions(storage, {
    review_id: "review-2",
    review_fingerprint: "current",
    finding_ids: ["ITEM-01"],
  });
  assert.equal(restored.entries["ITEM-01"].response_note, "Current note");
  assert.equal(restored.entries["ITEM-01"].disposition, "ready_for_recheck");
  assert.equal(restored.entries["ITEM-01"].reviewed, true);
  assert.equal(restored.entries["ITEM-01"].user_priority, "P1");
  assert.deepEqual(restored.rereview_required_finding_ids, []);
  assert.match(restored.warning, /decisions from 1 other round of this review are also saved/);
  // v0.3.3 stored an empty snapshot when a round was merely opened; that is not a decision.
  storage.setItem(reviewActionStorageKey("review-2", "looked-at"), JSON.stringify(generateReviewActionsPayload({
    source_review_id: "review-2", source_review_fingerprint: "looked-at", exported_at: "2026-07-12T13:00:00Z", entries: [],
  })));
  assert.equal(restoreBrowserReviewActions(storage, {
    review_id: "review-2", review_fingerprint: "current", finding_ids: ["ITEM-01"],
  }).warning, restored.warning);
});

test("review-ID-only legacy storage is conservatively rolled into a new round", () => {
  const storage = new MemoryStorage();
  const legacy = updateReviewAction(undefined, "ITEM-01", {
    disposition: "ready_for_recheck",
    response_note: "Keep the response.",
    user_priority: "P2",
    reviewed: true,
  }, "2026-07-12T11:00:00Z");
  storage.setItem("review-desk:v2:review-legacy", JSON.stringify({ "ITEM-01": legacy }));

  const restored = restoreBrowserReviewActions(storage, {
    review_id: "review-legacy",
    review_fingerprint: "current-ledger",
    finding_ids: ["ITEM-01"],
  });
  assert.equal(restored.entries["ITEM-01"].disposition, "open");
  assert.equal(restored.entries["ITEM-01"].reviewed, false);
  assert.equal(restored.entries["ITEM-01"].user_priority, "P2");
  assert.equal(restored.entries["ITEM-01"].response_note, "Keep the response.");
  assert.deepEqual(restored.rereview_required_finding_ids, ["ITEM-01"]);
  assert.ok(storage.getItem("review-desk:v2:review-legacy"), "legacy source data remains archived");
});

test("a synchronous browser snapshot commits and restores an unblurred note draft", () => {
  const storage = new MemoryStorage();
  const entries = { "ITEM-01": action("ITEM-01", "Earlier note", "2026-07-12T11:00:00Z") };
  const drafts = { "ITEM-01": "Typed but not blurred" };
  const originalEntries = structuredClone(entries);
  const originalDrafts = structuredClone(drafts);

  const saved = saveBrowserReviewActionSnapshot(storage, {
    persistence_mode: "local",
    source_review_id: "review-draft",
    source_review_fingerprint: "current-ledger",
    entries,
    draft_notes: drafts,
    at: "2026-07-12T12:00:00Z",
  });

  assert.equal(saved.persisted, true);
  assert.equal(saved.entries["ITEM-01"].response_note, "Typed but not blurred");
  assert.deepEqual(entries, originalEntries, "saving must not mutate the live action map");
  assert.deepEqual(drafts, originalDrafts, "saving must not mutate the live draft map");
  const restored = restoreBrowserReviewActions(storage, {
    review_id: "review-draft",
    review_fingerprint: "current-ledger",
    finding_ids: ["ITEM-01"],
  });
  assert.equal(restored.entries["ITEM-01"].response_note, "Typed but not blurred");
});

test("a synchronous browser snapshot preserves the latest decision state before a debounce", () => {
  const storage = new MemoryStorage();
  const latest = updateReviewAction(
    action("ITEM-01", "Response", "2026-07-12T11:00:00Z"),
    "ITEM-01",
    { disposition: "ready_for_recheck", user_priority: "P0", reviewed: true },
    "2026-07-12T11:30:00Z",
  );
  saveBrowserReviewActionSnapshot(storage, {
    persistence_mode: "local",
    source_review_id: "review-latest",
    source_review_fingerprint: "current-ledger",
    entries: { "ITEM-01": latest },
    at: "2026-07-12T12:00:00Z",
  });

  const restored = restoreBrowserReviewActions(storage, {
    review_id: "review-latest",
    review_fingerprint: "current-ledger",
    finding_ids: ["ITEM-01"],
  });
  assert.equal(restored.entries["ITEM-01"].disposition, "ready_for_recheck");
  assert.equal(restored.entries["ITEM-01"].user_priority, "P0");
  assert.equal(restored.entries["ITEM-01"].reviewed, true);
});

test("session-only snapshots never write browser storage", () => {
  const storage = new MemoryStorage();
  const result = saveBrowserReviewActionSnapshot(storage, {
    persistence_mode: "session",
    source_review_id: "review-session",
    source_review_fingerprint: "current-ledger",
    entries: { "ITEM-01": action("ITEM-01", "Current", "2026-07-12T11:00:00Z") },
    draft_notes: { "ITEM-01": "Session draft" },
    at: "2026-07-12T12:00:00Z",
  });
  assert.equal(result.persisted, false);
  assert.equal(result.entries["ITEM-01"].response_note, "Session draft");
  assert.equal(storage.length, 0);
});

test("a failed browser write leaves current action and draft maps untouched", () => {
  class FailingStorage extends MemoryStorage {
    setItem() { throw new Error("quota exceeded"); }
  }
  const storage = new FailingStorage();
  const entries = { "ITEM-01": action("ITEM-01", "Current", "2026-07-12T11:00:00Z") };
  const drafts = { "ITEM-01": "Unsaved draft" };
  const originalEntries = structuredClone(entries);
  const originalDrafts = structuredClone(drafts);

  assert.throws(() => saveBrowserReviewActionSnapshot(storage, {
    persistence_mode: "local",
    source_review_id: "review-failure",
    source_review_fingerprint: "current-ledger",
    entries,
    draft_notes: drafts,
    at: "2026-07-12T12:00:00Z",
  }), /quota exceeded/);
  assert.deepEqual(entries, originalEntries);
  assert.deepEqual(drafts, originalDrafts);
  assert.equal(storage.length, 0);
});

const REVIEW = { review_id: "review-tabs", review_fingerprint: "ledger", finding_ids: ["ITEM-01", "ITEM-02", "ITEM-03"] };

/** A browser tab reduced to what matters here: what it read, what it holds, and when it saves. */
class Tab {
  constructor(storage, review = REVIEW, mode = "local", at = "2026-07-12T09:00:00Z") {
    this.storage = storage;
    this.review = review;
    this.mode = mode;
    const opened = openBrowserReviewActions(storage, review, { persistence_mode: mode, at });
    this.entries = opened.entries;
    this.baseline = opened.baseline;
    this.opened = opened;
  }
  act(id, patch, at) {
    this.entries = { ...this.entries, [id]: recordAuthorAction(this.entries[id], id, patch, {}, at) };
    return this;
  }
  save(at = "2026-07-12T18:00:00Z", draft_notes = {}) {
    const result = saveBrowserReviewActionSnapshot(this.storage, {
      persistence_mode: this.mode,
      source_review_id: this.review.review_id,
      source_review_fingerprint: this.review.review_fingerprint,
      entries: this.entries,
      draft_notes,
      baseline: this.baseline,
      at,
    });
    this.entries = result.entries;
    this.baseline = result.baseline;
    return result;
  }
}

function stored(storage, review = REVIEW) {
  return restoreBrowserReviewActions(storage, review).entries;
}

test("closing an older tab that changed nothing keeps the decisions saved by a newer tab", () => {
  const storage = new MemoryStorage();
  const older = new Tab(storage);
  const newer = new Tab(storage);
  newer.act("ITEM-01", { reviewed: true, response_note: "Fix the boundary case." }, "2026-07-12T10:00:00Z").save();
  const saved = storage.getItem(reviewActionStorageKey("review-tabs", "ledger"));

  older.save();

  assert.equal(storage.getItem(reviewActionStorageKey("review-tabs", "ledger")), saved, "an unchanged tab must not write");
  assert.equal(older.entries["ITEM-01"].response_note, "Fix the boundary case.", "the older tab picks up the newer work");
});

test("two tabs that decide different comments both keep their decisions", () => {
  const storage = new MemoryStorage();
  const first = new Tab(storage);
  const second = new Tab(storage);
  first.act("ITEM-01", { user_priority: "P0" }, "2026-07-12T10:00:00Z").save();
  second.act("ITEM-02", { disposition: "deferred", reviewed: true }, "2026-07-12T10:01:00Z");
  const result = second.save();
  assert.deepEqual(result.conflict_finding_ids, []);
  assert.equal(stored(storage)["ITEM-01"].user_priority, "P0");
  assert.equal(stored(storage)["ITEM-02"].disposition, "deferred");
  assert.equal(listKeptActionCopies(storage, "review-tabs").length, 0);
});

test("two tabs that change different parts of one comment keep both changes", () => {
  const storage = new MemoryStorage();
  new Tab(storage).act("ITEM-01", { response_note: "Shared start." }, "2026-07-12T09:30:00Z").save();
  const first = new Tab(storage);
  const second = new Tab(storage);
  first.act("ITEM-01", { response_note: "Rewrite the paragraph." }, "2026-07-12T10:05:00Z").save();
  // The second tab acted earlier but saves later.
  second.act("ITEM-01", { disposition: "not_relevant", reviewed: true }, "2026-07-12T10:00:00Z");
  assert.deepEqual(second.save().conflict_finding_ids, []);
  const entry = stored(storage)["ITEM-01"];
  assert.deepEqual([entry.disposition, entry.reviewed, entry.response_note], ["not_relevant", true, "Rewrite the paragraph."]);
});

test("a real conflict keeps this tab's version and copies the other one aside first", () => {
  const storage = new MemoryStorage();
  const first = new Tab(storage);
  const second = new Tab(storage);
  first.act("ITEM-01", { response_note: "Version from the first tab." }, "2026-07-12T10:00:00Z").save();
  const replaced = storage.getItem(reviewActionStorageKey("review-tabs", "ledger"));
  const result = second.save("2026-07-12T10:01:00Z", { "ITEM-01": "Version from the second tab." });

  assert.deepEqual(result.conflict_finding_ids, ["ITEM-01"]);
  assert.equal(stored(storage)["ITEM-01"].response_note, "Version from the second tab.");
  assert.deepEqual(listKeptActionCopies(storage, "review-tabs").map(({ reason, kept_at, text }) => ({ reason, kept_at, text })), [
    { reason: "other-tab", kept_at: "2026-07-12T10:01:00Z", text: replaced },
  ]);
  // The first tab changed nothing since, so it follows the stored version and does not fight back.
  assert.deepEqual(first.save().conflict_finding_ids, []);
  assert.equal(first.entries["ITEM-01"].response_note, "Version from the second tab.");
  assert.equal(listKeptActionCopies(storage, "review-tabs").length, 1);
});

test("nothing is overwritten when the other version cannot be copied aside", () => {
  const storage = new MemoryStorage();
  const first = new Tab(storage);
  const second = new Tab(storage);
  first.act("ITEM-01", { response_note: "First." }, "2026-07-12T10:00:00Z").save();
  const before = storage.getItem(reviewActionStorageKey("review-tabs", "ledger"));
  second.act("ITEM-01", { response_note: "Second." }, "2026-07-12T10:01:00Z");
  const write = storage.setItem;
  storage.setItem = (key, value) => {
    if (key.startsWith("review-desk:kept:")) throw new Error("quota exceeded");
    write.call(storage, key, value);
  };
  assert.throws(() => second.save(), /quota exceeded/);
  assert.equal(storage.getItem(reviewActionStorageKey("review-tabs", "ledger")), before);
  assert.equal(second.entries["ITEM-01"].response_note, "Second.");
});

test("work lost to a simultaneous write is saved again by the tab that still holds it", () => {
  const storage = new MemoryStorage();
  const key = reviewActionStorageKey("review-tabs", "ledger");
  const first = new Tab(storage);
  first.act("ITEM-01", { user_priority: "P0" }, "2026-07-12T10:00:00Z").save();
  const beforeSecondChange = storage.getItem(key);
  first.act("ITEM-01", { reviewed: true }, "2026-07-12T10:01:00Z").save();
  storage.setItem(key, beforeSecondChange); // another tab wrote from what it read a moment earlier
  first.save();
  assert.equal(stored(storage)["ITEM-01"].reviewed, true);
});

test("an unchanged tab does not bring back actions that were cleared elsewhere", () => {
  const storage = new MemoryStorage();
  new Tab(storage).act("ITEM-01", { user_priority: "P0" }, "2026-07-12T10:00:00Z").save();
  const idle = new Tab(storage);
  clearBrowserReviewActions(storage, "review-tabs");
  assert.equal(idle.save().persisted, false);
  assert.equal(storage.length, 0);
  assert.equal(idle.entries["ITEM-01"].user_priority, "P0", "the open tab still shows them");
  idle.baseline = EMPTY_ACTION_BASELINE; // the author chooses "Save in this browser" again
  assert.equal(idle.save().persisted, true);
  assert.equal(stored(storage)["ITEM-01"].user_priority, "P0");
});

test("an open tab stops saving when its review is cleared elsewhere, even after an export", () => {
  const storage = new MemoryStorage();
  const follow = (tab, draft_notes = {}) => followSavedActions(storage, REVIEW, { baseline: tab.baseline, entries: tab.entries, draft_notes });
  const empty = new Tab(storage);
  const holder = new Tab(storage).act("ITEM-01", { response_note: "Private note." }, "2026-07-12T10:00:00Z");
  holder.save();
  assert.equal(follow(holder), "unchanged");
  assert.equal(follow(empty), "combine");
  empty.save();

  clearBrowserReviewActions(storage, "review-tabs");
  // What was exported does not matter: saving again would bring the cleared note back.
  assert.equal(follow(holder), "stop_saving");
  const blank = { baseline: { raw: "{}", entries: {} }, entries: {} };
  assert.equal(follow(blank, { "ITEM-01": "Half a sentence" }), "stop_saving");
  assert.equal(follow(blank), "start_over");
});

test("a browser that blocks storage still opens the review and reports the first unsaved decision", () => {
  const blocked = browserActionStorage(() => { throw new Error("SecurityError"); });
  const tab = new Tab(blocked);
  assert.deepEqual([tab.entries, tab.opened.warning], [{}, ""]);
  assert.equal(tab.save().persisted, true, "nothing to save yet");
  tab.act("ITEM-01", { reviewed: true }, "2026-07-12T10:00:00Z");
  assert.throws(() => tab.save(), /blocks local storage/);
  assert.equal(tab.entries["ITEM-01"].reviewed, true);
  assert.equal(clearBrowserReviewActions(blocked, "review-tabs"), 0);
  const storage = new MemoryStorage();
  assert.equal(browserActionStorage(() => storage), storage);
});

function round(review_fingerprint, finding_ids = REVIEW.finding_ids) {
  return { review_id: "review-tabs", review_fingerprint, finding_ids };
}

test("reopening round 1 to look at it does not make its notes the newest", () => {
  const storage = new MemoryStorage();
  new Tab(storage, round("round-1"), "local", "2026-07-01T09:00:00Z")
    .act("ITEM-01", { response_note: "Round 1 note." }, "2026-07-01T10:00:00Z").save("2026-07-01T10:00:00Z");
  new Tab(storage, round("round-2"), "local", "2026-07-02T09:00:00Z")
    .act("ITEM-01", { response_note: "Round 2 note, better.", user_priority: "P0" }, "2026-07-02T10:00:00Z").save("2026-07-02T10:00:00Z");
  // Earlier versions of Review Desk saved again on every opening, which moved exported_at.
  const roundOne = reviewActionStorageKey("review-tabs", "round-1");
  storage.setItem(roundOne, JSON.stringify({ ...JSON.parse(storage.getItem(roundOne)), exported_at: "2026-07-03T09:00:00Z" }));
  const before = storage.getItem(roundOne);
  new Tab(storage, round("round-1"), "local", "2026-07-03T10:00:00Z").save("2026-07-03T10:00:00Z");
  assert.equal(storage.getItem(roundOne), before, "looking at a round must not save it");

  const third = new Tab(storage, round("round-3"), "local", "2026-07-04T09:00:00Z");
  assert.equal(third.entries["ITEM-01"].response_note, "Round 2 note, better.");
  assert.equal(third.entries["ITEM-01"].user_priority, "P0");
});

test("a comment missing from one round is carried over from the round that had it", () => {
  const storage = new MemoryStorage();
  new Tab(storage, round("round-1"), "local", "2026-07-01T09:00:00Z")
    .act("ITEM-01", { response_note: "Kept from round 1." }, "2026-07-01T10:00:00Z")
    .act("ITEM-02", { response_note: "Old." }, "2026-07-01T10:00:00Z").save("2026-07-01T10:00:00Z");
  new Tab(storage, round("round-2", ["ITEM-02"]), "local", "2026-07-02T09:00:00Z")
    .act("ITEM-02", { response_note: "New." }, "2026-07-02T10:00:00Z").save("2026-07-02T10:00:00Z");
  const third = new Tab(storage, round("round-3"), "local", "2026-07-04T09:00:00Z");
  assert.equal(third.entries["ITEM-01"].response_note, "Kept from round 1.");
  assert.equal(third.entries["ITEM-02"].response_note, "New.");
  assert.deepEqual(third.opened.rereview_required_finding_ids.sort(), ["ITEM-01", "ITEM-02"]);
  assert.match(third.opened.warning, /decisions from 2 other rounds of this review were combined.*latest edit/);
});

test("carried-over actions are saved once, so a second tab reads the same history", () => {
  const storage = new MemoryStorage();
  new Tab(storage, round("round-1"), "local", "2026-07-01T09:00:00Z")
    .act("ITEM-01", { disposition: "ready_for_recheck", reviewed: true }, "2026-07-01T10:00:00Z").save("2026-07-01T10:00:00Z");
  const first = new Tab(storage, round("round-2"), "local", "2026-07-02T09:00:00Z");
  const second = new Tab(storage, round("round-2"), "local", "2026-07-02T09:05:00Z");
  assert.deepEqual(second.entries, first.entries);
  first.act("ITEM-01", { user_priority: "P1" }, "2026-07-02T10:00:00Z").save();
  second.act("ITEM-01", { response_note: "Note." }, "2026-07-02T10:01:00Z");
  assert.deepEqual(second.save().conflict_finding_ids, []);
  // Tab-only mode must not write the carried-over actions either.
  const length = storage.length;
  new Tab(storage, round("round-9"), "session");
  assert.equal(storage.length, length);
});

test("saved actions this version cannot read are copied aside before anything replaces them", () => {
  const storage = new MemoryStorage();
  const key = reviewActionStorageKey("review-tabs", "ledger");
  const future = JSON.stringify({ schema_version: "0.5", kind: "econ-review-actions", entries: ["newer data"] });
  storage.setItem(key, future);

  const tab = new Tab(storage);
  assert.match(tab.opened.warning, /left untouched.*Download kept copies/);
  assert.equal(listKeptActionCopies(storage, "review-tabs").length, 1, "the copy the warning offers must exist at once");
  tab.save();
  assert.equal(storage.getItem(key), future, "opening the review must leave the unreadable data alone");

  tab.act("ITEM-01", { user_priority: "P1" }, "2026-07-12T10:00:00Z").save();
  assert.equal(stored(storage)["ITEM-01"].user_priority, "P1");
  assert.deepEqual(listKeptActionCopies(storage, "review-tabs").map(({ reason, text }) => [reason, text]), [["unreadable", future]]);

  assert.equal(clearBrowserReviewActions(storage, "review-tabs"), 2);
  assert.equal(storage.length, 0, "clearing must not leave private notes in a kept copy");
});

test("a click on a comment imported from a computer with a fast clock still counts", () => {
  const imported = action("ITEM-01", "From a co-author.", "2026-07-12T13:00:00Z");
  const now = "2026-07-12T12:00:00Z";
  assert.throws(() => updateReviewAction(imported, "ITEM-01", { reviewed: true }, now), /cannot move backwards/);
  const clicked = recordAuthorAction(imported, "ITEM-01", { reviewed: true }, {}, now);
  assert.equal(clicked.reviewed, true);
  assert.equal(clicked.updated_at, "2026-07-12T13:00:00Z");
  assert.equal(recordAuthorAction(clicked, "ITEM-01", { reviewed: false }, { type: "reversed" }, "2026-07-12T14:00:00Z").updated_at, "2026-07-12T14:00:00Z");
});
