# Engine files

This folder holds the Stockfish engine that runs in the browser. The files are not in git.

- Source package: `stockfish` 19.0.1 on npm (Stockfish.js by Nathan Rugg, Stockfish 19).
- License: GPL-3.0. The full text is in `Copying.txt`, copied next to the engine.
- Source code: https://github.com/nmrugg/stockfish.js and https://github.com/official-stockfish/Stockfish
- Our code talks to the engine only through UCI messages in a Web Worker.

`lib/engine/engine.json` holds the sha256 of both lite files. The copy script stops when the npm files differ from it. The API holds the `.js` hash as `ENGINE_SHA256`, and an API test compares the two.

To copy the files, run `npm run engine:copy -w @premove/web`. `npm run dev` and `npm run build` run it first.
