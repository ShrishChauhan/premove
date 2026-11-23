// Copies the Stockfish engine files from the pinned npm package into public/engine/.
// The files stay out of git. Stockfish is GPL-3.0: it ships as separate files and
// our code talks to it only through UCI messages (ADR 0004).
// It first checks the npm files against the hashes in lib/engine/engine.json.
// The API holds the same .js hash as ENGINE_SHA256, and an API test compares the two.
// Usage: node scripts/copy-engine.mjs [--full]
import { createHash } from "node:crypto";
import { copyFileSync, mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const binDir = join(dirname(require.resolve("stockfish")), "bin");
const pkgDir = dirname(binDir);
const outDir = fileURLToPath(new URL("../public/engine/", import.meta.url));

const engine = JSON.parse(
  readFileSync(new URL("../lib/engine/engine.json", import.meta.url), "utf8"),
);
for (const [file, expected] of [
  [engine.file, engine.sha256],
  [engine.wasm, engine.wasm_sha256],
]) {
  const actual = createHash("sha256")
    .update(readFileSync(join(binDir, file)))
    .digest("hex");
  if (actual !== expected) {
    console.error(
      `Engine file hash differs from lib/engine/engine.json: ${file}. Update the file. A new .js hash also goes into ENGINE_SHA256 in the API.`,
    );
    process.exit(1);
  }
}

const files = [engine.file, engine.wasm];
// The full single build is about 99 MB. Only the local lab bench uses it. It never ships.
if (process.argv.includes("--full")) {
  files.push("stockfish-19-single.js", "stockfish-19-single.wasm");
}

mkdirSync(outDir, { recursive: true });
for (const file of files) {
  copyFileSync(join(binDir, file), join(outDir, file));
}
copyFileSync(join(pkgDir, "Copying.txt"), join(outDir, "Copying.txt"));
console.log(`Copied ${files.length} engine files to public/engine/`);
