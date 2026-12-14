import type { ReactNode } from "react";
import { Card } from "@/components/Card";
import { Mono } from "@/components/Mono";
import { SeverityMark } from "@/components/SeverityMark";
import type { Severity } from "@/lib/vocab";

type Counts = readonly (readonly [number, Severity])[];

const PHASES: readonly (readonly [string, number, Counts, string])[] = [
  ["Opening", 212, [[2, "inaccuracy"]], "0.9"],
  [
    "Middlegame",
    388,
    [
      [3, "blunder"],
      [5, "mistake"],
      [6, "inaccuracy"],
    ],
    "3.6",
  ],
  [
    "Endgame",
    141,
    [
      [2, "mistake"],
      [1, "inaccuracy"],
    ],
    "2.1",
  ],
];

const TYPES: readonly (readonly [string, Counts])[] = [
  [
    "Left a piece to be taken",
    [
      [2, "blunder"],
      [1, "mistake"],
    ],
  ],
  [
    "Missed winning a piece",
    [
      [4, "mistake"],
      [2, "inaccuracy"],
    ],
  ],
];

const WORDS: Record<Severity, readonly [string, string]> = {
  blunder: ["blunder", "blunders"],
  mistake: ["mistake", "mistakes"],
  inaccuracy: ["inaccuracy", "inaccuracies"],
};

const cell = "border-t border-line px-4 py-2 align-top";
const head =
  "px-4 pb-1.5 text-left text-small font-normal whitespace-nowrap text-muted";
const caption = "px-4 pt-3 pb-1.5 text-left text-small font-medium";
const numeric = "text-right text-small font-mono tabular-nums max-xl:hidden";

function Severities({ counts }: { counts: Counts }) {
  return (
    <span className="flex flex-wrap gap-x-2.5 gap-y-0.5 text-small">
      {counts.map(([count, severity]) => (
        <SeverityMark
          key={severity}
          severity={severity}
          word={`${count} ${WORDS[severity][count === 1 ? 0 : 1]}`}
          className="font-normal"
        />
      ))}
    </span>
  );
}

function PanelHead({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-b border-line px-4 pt-3.5 pb-2.5">
      <b className="text-small font-medium">{title}</b>
      <span className="text-small text-muted">{children}</span>
    </div>
  );
}

export function WeakSpotsPanel() {
  return (
    <Card
      role="group"
      aria-label="Weak spots from 24 reviewed games: most flagged moves come in the middlegame"
      className="w-full overflow-hidden p-0"
    >
      <PanelHead title="Weak spots">
        From your <Mono>24</Mono> newest reviewed games
      </PanelHead>
      <table className="w-full border-collapse">
        <caption className={caption}>By phase</caption>
        <thead>
          <tr>
            <th scope="col" className={head}>
              Phase
            </th>
            <th scope="col" className={`${head} text-right max-xl:hidden`}>
              Moves
            </th>
            <th scope="col" className={head}>
              Mistakes found
            </th>
            <th scope="col" className={`${head} text-right max-xl:hidden`}>
              Per 100
            </th>
          </tr>
        </thead>
        <tbody>
          {PHASES.map(([phase, moves, counts, per100]) => (
            <tr key={phase}>
              <td className={`${cell} text-small font-medium`}>{phase}</td>
              <td className={`${cell} ${numeric}`}>{moves}</td>
              <td className={cell}>
                <Severities counts={counts} />
              </td>
              <td className={`${cell} ${numeric}`}>{per100}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <table className="w-full border-collapse">
        <caption className={caption}>By type</caption>
        <tbody>
          {TYPES.map(([type, counts]) => (
            <tr key={type}>
              <td className={`${cell} text-small font-medium`}>{type}</td>
              <td className={cell}>
                <Severities counts={counts} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}
