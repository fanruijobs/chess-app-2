import { describe, expect, it } from "vitest";

import { lichessAnalysisUrl } from "./lichess";

describe("lichessAnalysisUrl", () => {
  it("encodes spaces as underscores in the FEN path", () => {
    expect(
      lichessAnalysisUrl(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
      ),
    ).toBe(
      "https://lichess.org/analysis/rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR_w_KQkq_-_0_1",
    );
  });

  it("trims the FEN", () => {
    expect(
      lichessAnalysisUrl("8/8/8/8/8/8/8/K6k b - - 0 1  "),
    ).toBe("https://lichess.org/analysis/8/8/8/8/8/8/8/K6k_b_-_-_0_1");
  });
});
