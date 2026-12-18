/**
 * True when chessground cannot derive the resulting board from the drag alone
 * and must be redrawn from chess.js's FEN (en passant, castling, promotion,
 * or a rejected move).
 */
export function moveNeedsFenSync(move: any): boolean {
  if (!move) return true;
  if (
    move.isEnPassant?.() ||
    move.isKingsideCastle?.() ||
    move.isQueensideCastle?.() ||
    move.isPromotion?.()
  ) {
    return true;
  }
  const flags = typeof move.flags === "string" ? move.flags : "";
  return /[epkq]/.test(flags);
}
