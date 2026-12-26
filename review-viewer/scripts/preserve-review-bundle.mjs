import { lstat, mkdir, mkdtemp, readdir, rename, rm } from "node:fs/promises";
import { basename, dirname, resolve } from "node:path";

async function pathExists(path) {
  try {
    await lstat(path);
    return true;
  } catch (error) {
    if (error?.code === "ENOENT") return false;
    throw error;
  }
}

/**
 * Stop while another run has a review set aside, or left copies in public/.
 * Two runs at once would delete the review, and a build would copy it.
 */
export async function stopOnReviewCopies(viewerRoot) {
  const copies = [];
  for (const [folder, pattern] of [
    [viewerRoot, /^\.review-test-backup-/],
    [resolve(viewerRoot, "public"), /^\.review(?:-test-backup|s-stage|s-backup)-/],
  ]) {
    if (!(await pathExists(folder))) continue;
    for (const name of await readdir(folder)) {
      const path = resolve(folder, name);
      // A test run without a review to set aside has an empty folder.
      if (pattern.test(name) && (await readdir(path)).length > 0) copies.push(path);
    }
  }
  if (copies.length === 0) return;
  console.error([
    "Stopped: another test or sync left review copies here, or is still using them:",
    ...copies.map((path) => `  ${path}`),
    "If nothing else is running, move what you need out of these folders and delete them.",
  ].join("\n"));
  process.exit(1);
}

/**
 * Run an operation with the target directory absent, then restore any prior
 * directory byte-for-byte even when the operation fails.
 */
export async function withPreservedReviewBundle(reviewsRoot, operation) {
  const parent = dirname(reviewsRoot);
  await mkdir(parent, { recursive: true });
  // Keep the temporary backup outside `public/`; otherwise the site build can
  // copy a confidential pre-test bundle into dist while the test is running.
  const backupRoot = await mkdtemp(resolve(dirname(parent), ".review-test-backup-"));
  const savedReviews = resolve(backupRoot, basename(reviewsRoot));
  const existed = await pathExists(reviewsRoot);
  if (existed) await rename(reviewsRoot, savedReviews);

  try {
    return await operation();
  } finally {
    await rm(reviewsRoot, { recursive: true, force: true });
    if (existed) await rename(savedReviews, reviewsRoot);
    await rm(backupRoot, { recursive: true, force: true });
  }
}
