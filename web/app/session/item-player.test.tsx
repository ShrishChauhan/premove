import type { components } from "@premove/api-client";
import type { Eval, Line } from "@premove/chess-core";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { ItemPlayer } from "@/app/session/item-player";
import type { ItemEngine } from "@/lib/session/engine";
import type { Threat } from "@/lib/session/null-move";

type TodayItem = components["schemas"]["TodayItem"];

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const line = (value: Eval, pv: string[]): Line => ({ uci: pv[0] ?? "", eval: value, pv });

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -";
// e4 and d4 are close, so the position is not critical and no why check follows.
const START_LINES = [
  line(cp(30), ["e2e4", "e7e5"]),
  line(cp(25), ["d2d4", "d7d5"]),
  line(cp(20), ["g1f3", "g8f6"]),
];

afterEach(cleanup);

function item(fields: Partial<TodayItem>): TodayItem {
  return {
    item_id: "00000000-0000-0000-0000-000000000001",
    epd: START,
    kind: "better_move",
    role: "core",
    rating: null,
    solution_uci: ["e2e4"],
    source: "user_game",
    themes: [],
    concepts: [],
    ...fields,
  };
}

function fakeEngine(lines: Line[] = START_LINES, threat?: Threat) {
  const engine: ItemEngine = {
    searchItem: vi.fn(async () => lines),
    searchThreat: vi.fn(async () => threat),
    searchAfter: vi.fn(async () => [line(cp(-200), ["e7e5"])]),
    threatAfter: vi.fn(async () => undefined),
    searchDeep: vi.fn(async () => []),
    timings: [],
  };
  return engine;
}

function square(name: string): HTMLElement {
  return screen.getByRole("button", { name: new RegExp(`^${name}( |,|$)`) });
}

async function play(uci: string) {
  await screen.findAllByRole("button", { name: /^[a-h][1-8]( |$)/ });
  fireEvent.click(square(uci.slice(0, 2)));
  fireEvent.click(square(uci.slice(2, 4)));
}

test("the solution move ends the item correct with no hints", async () => {
  const onDone = vi.fn();
  render(<ItemPlayer item={item({})} engine={fakeEngine()} onDone={onDone} />);
  await play("e2e4");
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(onDone).toHaveBeenCalledWith(
    expect.objectContaining({
      item_id: "00000000-0000-0000-0000-000000000001",
      correct: true,
      hints_used: 0,
      skipped: false,
    }),
    { dropped: false },
  );
});

test("hint 1 runs the threat search, then shows the hint", async () => {
  const engine = fakeEngine();
  render(<ItemPlayer item={item({})} engine={engine} onDone={() => {}} />);
  fireEvent.click(await screen.findByRole("button", { name: "Show a hint" }));
  expect(await screen.findByTestId("hint")).toBeTruthy();
  expect(engine.searchThreat).toHaveBeenCalledWith(expect.stringMatching(/^rnbqkbnr\/pppppppp\//));
});

test("a failed threat search still shows hint 1", async () => {
  const engine = fakeEngine();
  engine.searchThreat = vi.fn(async () => {
    throw new Error("engine failed");
  });
  render(<ItemPlayer item={item({})} engine={engine} onDone={() => {}} />);
  fireEvent.click(await screen.findByRole("button", { name: "Show a hint" }));
  expect(await screen.findByTestId("hint")).toBeTruthy();
});

test("the ladder marks squares, then shows the move only after one try", async () => {
  const onDone = vi.fn();
  render(<ItemPlayer item={item({})} engine={fakeEngine()} onDone={onDone} />);
  fireEvent.click(await screen.findByRole("button", { name: "Show a hint" }));
  fireEvent.click(await screen.findByRole("button", { name: "Mark the squares" }));
  expect(screen.getByTestId("hint").textContent).toBe("Your pawn on e2 is marked. What can it do?");
  expect(square("e2").dataset.hint).toBe("true");
  expect(square("e2").getAttribute("aria-label")).toBe("e2 white pawn, marked");

  const locked = screen.getByRole("button", { name: "Show the move" }) as HTMLButtonElement;
  expect(locked.disabled).toBe(true);
  expect(screen.getByText("Try one move first.")).toBeTruthy();

  await play("a2a3");
  const retry = await screen.findByRole("button", { name: "Try again" });
  expect(screen.queryByTestId("hint")).toBeNull();
  fireEvent.click(retry);
  expect(screen.getByTestId("hint").textContent).toBe("Your pawn on e2 is marked. What can it do?");
  const open = (await screen.findByRole("button", { name: "Show the move" })) as HTMLButtonElement;
  expect(open.disabled).toBe(false);
  expect(screen.queryByText("Try one move first.")).toBeNull();
  fireEvent.click(open);
  expect(screen.getByTestId("hint").textContent).toBe("The engine plays 1. e4 e5.");
  expect(square("e4").dataset.hint).toBe("true");

  await play("e2e4");
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(onDone).toHaveBeenCalledWith(expect.objectContaining({ correct: false, hints_used: 3 }), {
    dropped: false,
  });
});

test("a wrong move shows the refutation, then the target ends the item not correct", async () => {
  const onDone = vi.fn();
  render(<ItemPlayer item={item({})} engine={fakeEngine()} onDone={onDone} />);
  await play("a2a3");
  fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
  await play("e2e4");
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(onDone).toHaveBeenCalledWith(expect.objectContaining({ correct: false, hints_used: 0 }), {
    dropped: false,
  });
});

test("skip ends the item skipped, and the close item has no skip", async () => {
  const onDone = vi.fn();
  const { unmount } = render(<ItemPlayer item={item({})} engine={fakeEngine()} onDone={onDone} />);
  fireEvent.click(await screen.findByRole("button", { name: "Skip" }));
  await waitFor(() =>
    expect(onDone).toHaveBeenCalledWith(expect.objectContaining({ skipped: true }), {
      dropped: false,
    }),
  );
  unmount();

  render(<ItemPlayer item={item({ role: "close" })} engine={fakeEngine()} onDone={() => {}} />);
  await screen.findByRole("button", { name: "Show a hint" });
  expect(screen.queryByRole("button", { name: "Skip" })).toBeNull();
});

test("a dropped which-blunder ends at once with time_ms 0", async () => {
  const onDone = vi.fn();
  // The played move e2e4 is the browser's best move, so the item drops.
  const blunder = item({ kind: "which_blunder" });
  render(<ItemPlayer item={blunder} engine={fakeEngine()} onDone={onDone} />);
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(onDone).toHaveBeenCalledWith(
    {
      item_id: blunder.item_id,
      correct: false,
      hints_used: 0,
      skipped: true,
      time_ms: 0,
      refutations: 0,
      punishments_found: 0,
    },
    { dropped: true },
  );
});

test("which blunder shows the choices and a right pick ends the item", async () => {
  const onDone = vi.fn();
  const blunder = item({ kind: "which_blunder", solution_uci: ["a2a3"] });
  render(<ItemPlayer item={blunder} engine={fakeEngine()} onDone={onDone} />);
  const choices = await screen.findByRole("group", { name: "Choices" });
  fireEvent.click(within(choices).getByRole("button", { name: "a3" }));
  await waitFor(() =>
    expect(onDone).toHaveBeenCalledWith(expect.objectContaining({ correct: true }), {
      dropped: false,
    }),
  );
});

test("an answer after unmount changes nothing", async () => {
  let finish: (lines: Line[]) => void = () => {};
  const engine = fakeEngine();
  engine.searchItem = vi.fn(() => new Promise<Line[]>((resolve) => (finish = resolve)));
  const onDone = vi.fn();
  const { unmount } = render(
    <ItemPlayer item={item({ kind: "which_blunder" })} engine={engine} onDone={onDone} />,
  );
  unmount();
  finish(START_LINES);
  await new Promise((resolve) => setTimeout(resolve, 10));
  expect(onDone).not.toHaveBeenCalled();
});

test("item status lines sit in a status region that stays mounted", async () => {
  const engine = fakeEngine();
  engine.searchAfter = vi.fn(() => new Promise<Line[]>(() => {}));
  render(<ItemPlayer item={item({})} engine={engine} onDone={() => {}} />);
  const status = screen.getByRole("status");
  await play("a2a3");
  expect(await within(status).findByText("Checking your move")).toBeTruthy();
  expect(screen.getByRole("status")).toBe(status);
});

// Design row D3: find the punishment first.

test("the predict arm asks for the punishment, then logs it as found", async () => {
  const onDone = vi.fn();
  render(
    <ItemPlayer item={item({ punish_arm: "predict" })} engine={fakeEngine()} onDone={onDone} />,
  );
  await play("a2a3");
  expect(await screen.findByRole("heading", { name: "Find the punishment" })).toBeTruthy();
  await play("e7e5");
  expect((await screen.findByTestId("punish-result")).textContent).toBe("You found it.");
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await play("e2e4");
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(onDone).toHaveBeenCalledWith(
    expect.objectContaining({ correct: false, refutations: 1, punishments_found: 1 }),
    { dropped: false },
  );
});

test("Show it names the punishment and logs it as not found", async () => {
  const onDone = vi.fn();
  render(
    <ItemPlayer item={item({ punish_arm: "predict" })} engine={fakeEngine()} onDone={onDone} />,
  );
  await play("a2a3");
  fireEvent.click(await screen.findByRole("button", { name: "Show it" }));
  expect(screen.getByTestId("punish-result").textContent).toBe("The punishment: e5.");
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await play("e2e4");
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(onDone).toHaveBeenCalledWith(
    expect.objectContaining({ refutations: 1, punishments_found: 0 }),
    { dropped: false },
  );
});

test("the show arm goes straight to the line and still counts it", async () => {
  const onDone = vi.fn();
  render(<ItemPlayer item={item({ punish_arm: "show" })} engine={fakeEngine()} onDone={onDone} />);
  await play("a2a3");
  expect(await screen.findByRole("heading", { name: "Why not my move" })).toBeTruthy();
  expect(screen.queryByTestId("punish-result")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await play("e2e4");
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(onDone).toHaveBeenCalledWith(
    expect.objectContaining({ refutations: 1, punishments_found: 0 }),
    { dropped: false },
  );
});

const GHOST = { uci: "d2d4", played_at: "2026-12-02T18:30:00Z" };

test("a correct solve shows the game move as a ghost with its date, then Next ends it", async () => {
  vi.useFakeTimers({ now: new Date("2026-12-16T12:00:00Z"), toFake: ["Date"] });
  try {
    const onDone = vi.fn();
    render(<ItemPlayer item={item({ ghost: GHOST })} engine={fakeEngine()} onDone={onDone} />);
    await play("e2e4");
    const ghostLine = await screen.findByTestId("ghost-line");
    expect(ghostLine.textContent).toMatch(/^Dec [23], you\. Today, you\.$/);
    expect(square("d4").getAttribute("aria-label")).toBe("d4, ghost white pawn, your game move");
    expect(square("e4").dataset.lastMove).toBe("true");
    expect(onDone).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
    expect(onDone).toHaveBeenCalledWith(expect.objectContaining({ correct: true }), {
      dropped: false,
    });
  } finally {
    vi.useRealTimers();
  }
});

test("a solve after a wrong move shows no ghost", async () => {
  const onDone = vi.fn();
  render(<ItemPlayer item={item({ ghost: GHOST })} engine={fakeEngine()} onDone={onDone} />);
  await play("f2f3");
  fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
  await play("e2e4");
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(screen.queryByTestId("ghost-line")).toBeNull();
  expect(document.querySelector("[data-ghost]")).toBeNull();
});

test("the sure arm shows the How sure? toggle with neither button pressed", async () => {
  render(<ItemPlayer item={item({})} engine={fakeEngine()} onDone={() => {}} howSure />);
  const group = await screen.findByRole("group", { name: "How sure?" });
  const sure = within(group).getByRole("button", { name: "Play, sure" });
  const guess = within(group).getByRole("button", { name: "Play, guessing" });
  expect(sure.getAttribute("aria-pressed")).toBe("false");
  expect(guess.getAttribute("aria-pressed")).toBe("false");
  fireEvent.click(sure);
  expect(sure.getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(guess);
  expect(guess.getAttribute("aria-pressed")).toBe("true");
  expect(sure.getAttribute("aria-pressed")).toBe("false");
});

test("the plain arm shows no toggle", async () => {
  render(<ItemPlayer item={item({})} engine={fakeEngine()} onDone={() => {}} />);
  await screen.findByRole("button", { name: "Show a hint" });
  expect(screen.queryByRole("group", { name: "How sure?" })).toBeNull();
});

test("a guessed move sends guess, and the toggle closes once the item ends", async () => {
  const onDone = vi.fn();
  render(<ItemPlayer item={item({})} engine={fakeEngine()} onDone={onDone} howSure />);
  fireEvent.click(await screen.findByRole("button", { name: "Play, guessing" }));
  await play("e2e4");
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(onDone).toHaveBeenCalledWith(
    expect.objectContaining({ correct: true, confidence: "guess" }),
    { dropped: false },
  );
  expect(screen.queryByRole("group", { name: "How sure?" })).toBeNull();
});

// Ra8 mates. Any other move is far worse, so the position is critical (row G4).
const BACK_RANK = "6k1/R4ppp/8/8/8/8/5PPP/6K1 w - -";
const BACK_RANK_LINES = [line({ kind: "mate", mate: 1 }, ["a7a8"]), line(cp(0), ["h2h3"])];

// The board takes moves once the why check is built.
async function boardOpen() {
  await waitFor(() => expect(square("a7")).toHaveProperty("disabled", false));
}

test("the G4 on arm asks the reason, shows the line, then opens the board", async () => {
  const onDone = vi.fn();
  const armed = item({ epd: BACK_RANK, solution_uci: ["a7a8"], why_arm: "on" });
  render(<ItemPlayer item={armed} engine={fakeEngine(BACK_RANK_LINES)} onDone={onDone} />);
  const group = await screen.findByRole("group", { name: "Reason" });
  expect(within(group).getAllByRole("button")).toHaveLength(3);
  fireEvent.click(within(group).getByRole("button", { name: "It wins material" }));
  expect(await screen.findByTestId("reason-line")).toHaveProperty(
    "textContent",
    "Not this one. The best move gives mate. Now find it.",
  );
  await boardOpen();
  await play("a7a8");
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(onDone.mock.calls[0]?.[0]).toMatchObject({ correct: true, why_check: "wrong" });
});

test("the G4 off arm opens the board with no question and sends unpicked", async () => {
  const onDone = vi.fn();
  const armed = item({ epd: BACK_RANK, solution_uci: ["a7a8"], why_arm: "off" });
  render(<ItemPlayer item={armed} engine={fakeEngine(BACK_RANK_LINES)} onDone={onDone} />);
  await boardOpen();
  expect(screen.queryByRole("group", { name: "Reason" })).toBeNull();
  await play("a7a8");
  // The D5 check after the solve stays in the off arm.
  const why = await screen.findByRole("group", { name: "Why" });
  fireEvent.click(within(why).getAllByRole("button")[0]!);
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(onDone.mock.calls[0]?.[0]).toMatchObject({ correct: true, why_check: "unpicked" });
});

test("a slide item reports the play-it-out step off while its flag is off", async () => {
  const onDone = vi.fn();
  const slide = item({ play_out: { arm: "play", elo: 1500 } });
  render(<ItemPlayer item={slide} engine={fakeEngine()} onDone={onDone} />);
  await play("e2e4");
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(onDone).toHaveBeenCalledWith(
    expect.objectContaining({ play_it_out: { outcome: "off", moves: 0 } }),
    { dropped: false },
  );
});

// Row session-line: whose move it is and what to do.

const instruction = () => screen.queryByTestId("instruction")?.textContent;

test.each(["puzzle", "better_move", "anything_here", "conversion"] as const)(
  "a %s item says whose move it is and what to do, the same for each kind",
  async (kind) => {
    render(<ItemPlayer item={item({ kind })} engine={fakeEngine()} onDone={() => {}} />);
    // Before the search ends the board takes no moves, so only the side shows.
    expect(instruction()).toBe("White to move.");
    await boardOpen();
    expect(instruction()).toBe("White to move. Find the best move.");
  },
);

test("the instruction names Black when Black moves", async () => {
  const epd = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq -";
  const lines = [line(cp(20), ["e7e5"]), line(cp(25), ["c7c5"])];
  const black = item({ epd, solution_uci: ["e7e5"] });
  render(<ItemPlayer item={black} engine={fakeEngine(lines)} onDone={() => {}} />);
  await boardOpen();
  expect(instruction()).toBe("Black to move. Find the best move.");
});

test("which blunder keeps its question and adds only the side to move", async () => {
  const blunder = item({ kind: "which_blunder", solution_uci: ["a2a3"] });
  render(<ItemPlayer item={blunder} engine={fakeEngine()} onDone={() => {}} />);
  await screen.findByText("Which move lost the most?");
  expect(instruction()).toBe("White to move.");
});

test("the instruction stays while a move is checked and hides on the refutation", async () => {
  const engine = fakeEngine();
  let answer: (lines: Line[]) => void = () => {};
  engine.searchAfter = vi.fn(() => new Promise<Line[]>((resolve) => (answer = resolve)));
  render(<ItemPlayer item={item({})} engine={engine} onDone={() => {}} />);
  await play("a2a3");
  await screen.findByText("Checking your move");
  expect(instruction()).toBe("White to move. Find the best move.");
  answer([line(cp(-200), ["e7e5"])]);
  const again = await screen.findByRole("button", { name: "Try again" });
  expect(instruction()).toBeUndefined();
  fireEvent.click(again);
  expect(instruction()).toBe("White to move. Find the best move.");
});

test("the G4 question and its answer line stand alone beside the side to move", async () => {
  const armed = item({ epd: BACK_RANK, solution_uci: ["a7a8"], why_arm: "on" });
  render(<ItemPlayer item={armed} engine={fakeEngine(BACK_RANK_LINES)} onDone={() => {}} />);
  const group = await screen.findByRole("group", { name: "Reason" });
  expect(instruction()).toBe("White to move.");
  fireEvent.click(within(group).getByRole("button", { name: "It gives mate" }));
  // The answer line already ends in "Now find it.", so the instruction does not repeat it.
  await screen.findByTestId("reason-line");
  expect(instruction()).toBe("White to move.");
});

test("the instruction is gone once the item is solved", async () => {
  const solved = item({ epd: BACK_RANK, solution_uci: ["a7a8"] });
  render(<ItemPlayer item={solved} engine={fakeEngine(BACK_RANK_LINES)} onDone={() => {}} />);
  await play("a7a8");
  await screen.findByRole("group", { name: "Why" });
  expect(instruction()).toBeUndefined();
});

test("the last reply shows while the user looks for the move, not during the refutation", async () => {
  const solution_uci = ["e2e4", "e7e5", "g1f3"];
  render(
    <ItemPlayer
      item={item({ kind: "puzzle", solution_uci })}
      engine={fakeEngine()}
      onDone={vi.fn()}
    />,
  );
  await play("e2e4");
  expect(await screen.findByText("Opponent played e5")).toBeTruthy();
  await play("a2a3");
  const retry = await screen.findByRole("button", { name: "Try again" });
  expect(screen.queryByText("Opponent played e5")).toBeNull();
  fireEvent.click(retry);
  expect(screen.getByText("Opponent played e5")).toBeTruthy();
});
