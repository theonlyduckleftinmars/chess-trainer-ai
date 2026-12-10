// Real Maia-2 output, never adjusted by hand: the blitz model run through the backend's
// own app.maia and app.human_view code for chess.com goals, with the opponent at the same
// rating as the player. A new position or rating means a new run of that code.
export const DEMO_FEN =
  "r1bq1rk1/ppp1npbp/3p1np1/3Pp3/2P1P3/2N2N2/PP2BPPP/R1BQ1RK1 w - - 1 9";

export const DEMO_CAPTION = "Move 9, White to play. An example position.";

export const DEMO_GOALS = [1100, 1500, 1900] as const;

export type DemoGoal = (typeof DEMO_GOALS)[number];

export type DemoMove = { san: string; uci: string; pct: number };

export const DEMO_MOVES: Record<DemoGoal, readonly DemoMove[]> = {
  1100: [
    { san: "Bg5", uci: "c1g5", pct: 31 },
    { san: "b4", uci: "b2b4", pct: 18 },
    { san: "h3", uci: "h2h3", pct: 11 },
  ],
  1500: [
    { san: "b4", uci: "b2b4", pct: 22 },
    { san: "Ne1", uci: "f3e1", pct: 19 },
    { san: "Bg5", uci: "c1g5", pct: 19 },
  ],
  1900: [
    { san: "Ne1", uci: "f3e1", pct: 50 },
    { san: "b4", uci: "b2b4", pct: 29 },
    { san: "Nd2", uci: "f3d2", pct: 5 },
  ],
};
