// The Maia worker's message handler. maia.worker.ts wires it to onnxruntime-web.
// It takes the model loader as an argument, so tests run it without onnxruntime-web.
import { eloBin, encodePosition, type MoveOdds, moveOdds } from "@/lib/maia/encode";

/** Runs the model on one encoded position and returns the 1,880 move logits. */
export type RunModel = (
  boards: Float32Array,
  eloSelf: number,
  eloOppo: number,
) => Promise<ArrayLike<number>>;

/** Loads the model file at a URL. */
export type LoadModel = (url: string) => Promise<RunModel>;

/** A request to the worker. `eloSelf` is the rating of the side to move. */
export type MaiaRequest = {
  id: number;
  url: string;
  fen: string;
  eloSelf: number;
  eloOppo: number;
};

/** The worker's answer. `fatal` means the model cannot run, so the client stops using it. */
export type MaiaReply =
  | { id: number; ok: true; moves: MoveOdds[]; ms: number }
  | { id: number; ok: false; error: string; fatal: boolean };

/**
 * Makes the worker's handler. The model loads on the first request and stays loaded.
 *
 * @param load - Loads the model file.
 * @returns A function that answers one request.
 */
export function createHandler(load: LoadModel): (request: MaiaRequest) => Promise<MaiaReply> {
  let model: Promise<RunModel> | null = null;
  return async ({ id, url, fen, eloSelf, eloOppo }) => {
    const fail = (error: unknown, fatal: boolean): MaiaReply => ({
      id,
      ok: false,
      error: error instanceof Error ? error.message : String(error),
      fatal,
    });
    let input;
    try {
      input = encodePosition(fen);
    } catch (error) {
      return fail(error, false);
    }
    try {
      model ??= load(url);
      const run = await model;
      const start = performance.now();
      const logits = await run(input.boards, eloBin(eloSelf), eloBin(eloOppo));
      const ms = performance.now() - start;
      return { id, ok: true, moves: moveOdds(logits, input.legal, input.black), ms };
    } catch (error) {
      return fail(error, true);
    }
  };
}
