import { readdir, rename, rm } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const viewerRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const publicRoot = resolve(viewerRoot, "public");
// Earlier versions built into dist/client, and a review may still be there.
const buildRoots = ["dist", "dist/client"].map((folder) => resolve(viewerRoot, folder));

async function namesIn(folder, pattern = /^/) {
  try {
    return (await readdir(folder)).filter((name) => pattern.test(name));
  } catch (error) {
    if (error?.code !== "ENOENT") throw error;
    return [];
  }
}

// A test run moves an existing review aside and back, so after an interruption
// this may be its only copy. Early versions kept it in public/, where the next
// build would copy it.
const testBackup = /^\.review-test-backup-/;
for (const name of await namesIn(publicRoot, testBackup)) {
  await rename(resolve(publicRoot, name), resolve(viewerRoot, name));
}

// Everything else is a copy: bundles, what an interrupted sync left, and
// whatever a build copied from public/.
for (const root of [publicRoot, ...buildRoots]) {
  const copies = await namesIn(root, /^(?:reviews|sample-review|\.review(?:-test-backup|s-stage|s-backup)-.*)$/);
  await Promise.all(copies.map((name) => rm(resolve(root, name), { recursive: true, force: true })));
}

// The test run itself calls this script while its own backup is in place.
if (!process.argv.includes("--in-test")) {
  for (const name of await namesIn(viewerRoot, testBackup)) {
    const path = resolve(viewerRoot, name);
    if ((await namesIn(path)).length === 0) continue;
    console.warn(`A test run set a review aside in ${path}. If no test is running now, move the review back or delete it.`);
  }
}
