import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";

import { describe, expect, it } from "vitest";

import { NOT_AFFILIATED } from "@/lib/chesscom/copy";

const APP = join(process.cwd(), "app");

// Every page and component under app/, tests left out.
function sources(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return sources(path);
    return entry.name.endsWith(".tsx") && !entry.name.endsWith(".test.tsx") ? [path] : [];
  });
}

describe("NOT_AFFILIATED", () => {
  it("says Premove is not affiliated with Chess.com", () => {
    expect(NOT_AFFILIATED).toBe("Premove is not affiliated with Chess.com.");
  });

  it("appears in every app file that names Chess.com, and no file writes it out", () => {
    const named = sources(APP).filter((path) => readFileSync(path, "utf8").includes("Chess.com"));
    const missing = named.filter((path) => {
      const text = readFileSync(path, "utf8");
      return !text.includes("NOT_AFFILIATED") || text.includes(NOT_AFFILIATED);
    });

    expect(named.length).toBeGreaterThan(0);
    expect(missing.map((path) => relative(APP, path))).toEqual([]);
  });
});
