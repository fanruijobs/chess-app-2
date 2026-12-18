import { describe, expect, it } from "vitest";

import { Chess } from "./vendor/chess.js";
import { moveNeedsFenSync } from "./chessMoves";

describe("moveNeedsFenSync", () => {
  it("resyncs en passant so the captured pawn is removed", () => {
    const chess = new Chess(
      "rnbqkbnr/ppppp1pp/8/4Pp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 2",
    );
    const move = chess.move({ from: "e5", to: "f6" });

    expect(move.isEnPassant()).toBe(true);
    expect(moveNeedsFenSync(move)).toBe(true);
    expect(chess.get("f5")).toBeUndefined();
  });

  it("resyncs promotions and castling", () => {
    const promotion = new Chess("8/P6k/8/8/8/8/8/K7 w - - 0 1").move({
      from: "a7",
      to: "a8",
      promotion: "q",
    });
    expect(moveNeedsFenSync(promotion)).toBe(true);

    const castle = new Chess(
      "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
    ).move({ from: "e1", to: "g1" });
    expect(moveNeedsFenSync(castle)).toBe(true);
  });

  it("leaves normal moves to chessground and resyncs rejected moves", () => {
    const normal = new Chess().move({ from: "e2", to: "e4" });
    expect(moveNeedsFenSync(normal)).toBe(false);
    expect(moveNeedsFenSync(null)).toBe(true);
  });
});
