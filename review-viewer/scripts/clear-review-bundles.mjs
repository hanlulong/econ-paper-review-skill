import { readdir, rm } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const viewerRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
// Earlier versions built into dist/client, and a review may still be there.
const builtRoots = [resolve(viewerRoot, "dist"), resolve(viewerRoot, "dist/client")];

async function copiedTestBackups(root) {
  try {
    return (await readdir(root))
      .filter((name) => name.startsWith(".review-test-backup-"))
      .map((name) => resolve(root, name));
  } catch (error) {
    if (error?.code !== "ENOENT") throw error;
    return [];
  }
}

const bundles = [resolve(viewerRoot, "public"), ...builtRoots]
  .flatMap((root) => [resolve(root, "reviews"), resolve(root, "sample-review")]);
const backups = (await Promise.all(builtRoots.map(copiedTestBackups))).flat();

await Promise.all([...bundles, ...backups].map((path) => rm(path, { recursive: true, force: true })));
