const goal = (
  site: string,
  time_class: string,
  current_rating: number,
  goal_rating: number,
) => ({ site, time_class, current_rating, goal_rating });

export const GOALS = [
  goal("chesscom", "rapid", 850, 1000),
  goal("lichess", "blitz", 900, 1100),
  goal("lichess", "correspondence", 1200, 1400),
  goal("chesscom", "correspondence", 1100, 1300),
  goal("lichess", "classical", 1300, 1500),
  goal("chesscom", "classical", 1400, 1600),
  goal("lichess", "bullet", 1500, 1700),
  goal("chesscom", "bullet", 1600, 1800),
  goal("lichess", "rapid", 1700, 1900),
  goal("chesscom", "blitz", 1800, 2000),
];

export const LONGEST_FIRST = [
  ["lichess", "correspondence"],
  ["lichess", "classical"],
  ["chesscom", "correspondence"],
  ["chesscom", "classical"],
  ["lichess", "bullet"],
  ["lichess", "blitz"],
  ["lichess", "rapid"],
  ["chesscom", "bullet"],
  ["chesscom", "blitz"],
  ["chesscom", "rapid"],
].map(([site, timeClass]) => goal(site, timeClass, 1888, 2888));
