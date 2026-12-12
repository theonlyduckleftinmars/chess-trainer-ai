import reviewed from "../src/test/fixtures/reviewedGame.json" with { type: "json" };

export const NAJDORF = {
  eco: "B90",
  name: "Sicilian Defense: Najdorf Variation",
};

export const gameId = (n: number) =>
  `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

export const aGame = (n: number, overrides: Record<string, unknown> = {}) => ({
  ...reviewed,
  id: gameId(n),
  external_id: `live-${n}`,
  ...overrides,
});

export const ACCOUNTS = {
  data: [
    {
      site: "chesscom",
      username: "rook_roller",
      last_synced_at: "2026-12-08T10:00:00Z",
    },
  ],
};
