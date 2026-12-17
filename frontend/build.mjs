import { cp, mkdir, rm, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(fileURLToPath(new URL(".", import.meta.url)));
const source = resolve(root, "public");
const output = resolve(root, "dist");
const apiBaseUrl = process.env.API_BASE_URL || "https://mixtape-api.onrender.com";

await rm(output, { recursive: true, force: true });
await mkdir(output, { recursive: true });
await cp(source, output, { recursive: true });
await writeFile(
  resolve(output, "config.js"),
  `window.APP_CONFIG = ${JSON.stringify({
    apiBaseUrl
  })};\n`
);
