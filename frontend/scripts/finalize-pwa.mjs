import { createHash } from "node:crypto";
import { readdir, readFile, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { validatePwa } from "./pwa-validation.mjs";

const rootDirectory = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const serviceWorkerPath = path.join(rootDirectory, "build", "client", "sw.js");
const clientAssetsPath = path.join(rootDirectory, "build", "client", "assets");

const [serviceWorker, assetNames] = await Promise.all([
    readFile(serviceWorkerPath, "utf8"),
    readdir(clientAssetsPath),
]);

const assetFingerprint = await Promise.all(
    assetNames.sort().map(async (name) => {
        const details = await stat(path.join(clientAssetsPath, name));
        return `${name}:${details.size}`;
    }),
);
const version = createHash("sha256")
    .update(assetFingerprint.join("\n"))
    .digest("hex")
    .slice(0, 12);
const finalized = serviceWorker.replace("__BUILD_VERSION__", version);

if (finalized === serviceWorker) {
    throw new Error("Service worker build-version placeholder was not found");
}

await writeFile(serviceWorkerPath, finalized, "utf8");
await validatePwa(rootDirectory, { built: true });
console.log(`PWA assets validated (cache version ${version}).`);
