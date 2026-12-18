export function lichessAnalysisUrl(fen: string): string {
  return `https://lichess.org/analysis/${fen.trim().replace(/\s+/g, "_")}`;
}
