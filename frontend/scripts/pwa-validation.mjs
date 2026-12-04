import { readFile, stat } from "node:fs/promises";
import path from "node:path";

function assert(condition, message) {
    if (!condition) throw new Error(message);
}

async function assertFile(filePath) {
    const details = await stat(filePath);
    assert(details.isFile() && details.size > 0, `Missing or empty file: ${filePath}`);
}

async function readPngSize(filePath) {
    const buffer = await readFile(filePath);
    const signature = buffer.subarray(0, 8).toString("hex");
    assert(signature === "89504e470d0a1a0a", `Invalid PNG: ${filePath}`);
    return {
        width: buffer.readUInt32BE(16),
        height: buffer.readUInt32BE(20),
    };
}

export async function validatePwa(rootDirectory, { built = false } = {}) {
    const publicDirectory = path.join(rootDirectory, "public");
    const outputDirectory = path.join(rootDirectory, "build", "client");
    const assetDirectory = built ? outputDirectory : publicDirectory;
    const manifestPath = path.join(assetDirectory, "manifest.webmanifest");
    const serviceWorkerPath = path.join(assetDirectory, "sw.js");

    const manifest = JSON.parse(await readFile(manifestPath, "utf8"));
    assert(manifest.name && manifest.short_name, "Manifest needs name and short_name");
    assert(manifest.start_url === "/", "Manifest start_url must be /");
    assert(manifest.display === "standalone", "Manifest must use standalone display");
    assert(manifest.theme_color === "#2563eb", "Manifest theme color is incorrect");

    const requiredIcons = [
        ["icons/dukaos-192.png", 192],
        ["icons/dukaos-512.png", 512],
        ["icons/dukaos-maskable-512.png", 512],
    ];

    for (const [relativePath, expectedSize] of requiredIcons) {
        const icon = manifest.icons?.find((item) => item.src === `/${relativePath}`);
        assert(icon, `Manifest is missing ${relativePath}`);
        const filePath = path.join(assetDirectory, relativePath);
        await assertFile(filePath);
        const size = await readPngSize(filePath);
        assert(
            size.width === expectedSize && size.height === expectedSize,
            `${relativePath} must be ${expectedSize}x${expectedSize}`,
        );
    }

    for (const asset of ["offline.html", "offline.css", "offline.js", "print-reports.css", "print-on-load.js"]) {
        await assertFile(path.join(assetDirectory, asset));
    }
    await assertFile(serviceWorkerPath);
    const serviceWorker = await readFile(serviceWorkerPath, "utf8");
    assert(serviceWorker.includes('url.pathname.startsWith("/api/")'), "API cache bypass is missing");
    assert(serviceWorker.includes('const OFFLINE_URL = "/offline.html"'), "Offline fallback is missing");
    for (const asset of ["/offline.css", "/offline.js", "/print-reports.css", "/print-on-load.js"]) {
        assert(serviceWorker.includes(`"${asset}"`), `Service worker precache is missing ${asset}`);
    }

    if (built) {
        assert(!serviceWorker.includes("__BUILD_VERSION__"), "Build version was not finalized");
        assert(/dukaos-pwa-[a-f0-9]{12}/.test(serviceWorker), "Invalid build cache version");
    }

    return { manifest, assetDirectory };
}
