// Copies the Stockfish engine files from the pinned npm package into public/engine/.
// The files stay out of git. Stockfish is GPL-3.0: it ships as separate files and
// our code talks to it only through UCI messages (ADR 0004).
// Usage: node scripts/copy-engine.mjs [--full]
import { copyFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const binDir = join(dirname(require.resolve("stockfish")), "bin");
const pkgDir = dirname(binDir);
const outDir = fileURLToPath(new URL("../public/engine/", import.meta.url));

const files = ["stockfish-19-lite-single.js", "stockfish-19-lite-single.wasm"];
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
