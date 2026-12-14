import { shuffled, type Random } from "../mastery";

const FILES = "abcdefgh";
const CHOICES = 4;

function nearBy(index: number) {
  return index < 7 ? index + 1 : index - 1;
}

function nearBelow(index: number) {
  return index > 0 ? index - 1 : index + 1;
}

export function choicesFor(
  square: string,
  random: Random = Math.random,
): string[] {
  const file = FILES.indexOf(square[0]!);
  const rank = Number(square[1]) - 1;
  const name = (f: number, r: number) => `${FILES[f]}${r + 1}`;
  const confusable = new Set([
    name(7 - file, 7 - rank),
    name(file, 7 - rank),
    name(7 - file, rank),
    name(file, nearBy(rank)),
    name(nearBy(file), rank),
    name(file, nearBelow(rank)),
  ]);
  confusable.delete(square);
  return shuffled(
    [square, ...shuffled([...confusable], random).slice(0, CHOICES - 1)],
    random,
  );
}
