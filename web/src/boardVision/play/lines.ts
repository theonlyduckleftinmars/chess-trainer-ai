import raw from "./lines.json";

export type LineMove = {
  readonly from: string;
  readonly to: string;
  readonly san: string;
};

export type OpeningLine = {
  readonly name: string;
  readonly moves: readonly LineMove[];
};

export const LINES: readonly OpeningLine[] = raw.map(({ name, moves }) => ({
  name,
  moves: moves.map(([uci, san]) => ({
    from: uci!.slice(0, 2),
    to: uci!.slice(2, 4),
    san: san!,
  })),
}));
