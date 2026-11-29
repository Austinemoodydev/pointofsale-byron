import path from "node:path";
import { fileURLToPath } from "node:url";
import { validatePwa } from "./pwa-validation.mjs";

const rootDirectory = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
await validatePwa(rootDirectory, { built: true });
console.log("PWA validation passed.");
