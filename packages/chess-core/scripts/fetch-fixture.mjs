// Downloads a user's last games from the Lichess export as ndjson, for test fixtures.
// Usage: node scripts/fetch-fixture.mjs <username> [max] > fixtures/<name>.ndjson

const [username, max = "50"] = process.argv.slice(2);
if (!username) {
  console.error("Usage: node scripts/fetch-fixture.mjs <username> [max]");
  process.exit(1);
}

// Same query as the report import (docs/product/phase-c-decisions.md).
const params = new URLSearchParams({
  max,
  clocks: "true",
  evals: "true",
  opening: "true",
  division: "true",
  accuracy: "true",
  finished: "true",
});
const url = `https://lichess.org/api/games/user/${encodeURIComponent(username)}?${params}`;
const response = await fetch(url, {
  headers: {
    Accept: "application/x-ndjson",
    // Lichess returns 404 to non-browser user agents.
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/156.0",
  },
});
if (!response.ok) {
  console.error(`Lichess returned ${response.status}`);
  process.exit(1);
}

// chess-core never reads these analysis fields. Dropping them keeps the fixture small.
const dropped = ["best", "variation", "judgment"];
const lines = (await response.text()).split("\n").filter((line) => line.trim() !== "");
for (const line of lines) {
  const game = JSON.parse(line);
  for (const entry of game.analysis ?? []) {
    for (const key of dropped) delete entry[key];
  }
  process.stdout.write(JSON.stringify(game) + "\n");
}
