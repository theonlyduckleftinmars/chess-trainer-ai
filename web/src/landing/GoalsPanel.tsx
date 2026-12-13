import { RefreshCw } from "lucide-react";
import { ArrowGlyph } from "@/components/ui/button";
import { Card, CardInset } from "@/components/Card";
import { Mono } from "@/components/Mono";
import type { Site } from "@/lib/vocab";
import { SiteMark } from "./Marks";

const GOALS = [
  ["Lichess Blitz", 1512, 1700],
  ["chess.com Rapid", 1320, 1450],
] as const;

const ACCOUNTS: readonly (readonly [Site, string, string, string | null])[] = [
  [
    "lichess",
    "Lichess",
    "Imported 2 hours ago",
    "Imported your newest 3 games. 1 game is being reviewed.",
  ],
  ["chesscom", "chess.com", "Imported 1 day ago", null],
];

function Account({
  site,
  name,
  when,
  note,
}: {
  site: Site;
  name: string;
  when: string;
  note: string | null;
}) {
  return (
    <li className="grid gap-2">
      <div className="grid grid-cols-[24px_minmax(0,1fr)_auto] items-center gap-2.5 px-4 py-1">
        <span className="grid size-6 place-items-center rounded-tile bg-paper inset-ring-1 inset-ring-ink/12">
          <SiteMark site={site} className="size-4" />
        </span>
        <span className="text-small font-medium">
          {name}
          <small className="block text-small font-normal text-muted">
            {when}
          </small>
        </span>
        <span
          aria-hidden="true"
          className="inline-flex items-center gap-1.5 px-2 text-small font-medium underline decoration-line-strong underline-offset-4"
        >
          <RefreshCw className="size-[15px]" />
          Sync
        </span>
      </div>
      {note && (
        <CardInset className="mx-4 ml-[50px] border border-line text-small text-muted">
          {note}
        </CardInset>
      )}
    </li>
  );
}

export function GoalsPanel() {
  return (
    <Card
      role="group"
      aria-label="Goals for Lichess Blitz and chess.com Rapid, and both linked accounts with their Sync buttons"
      className="w-full overflow-hidden p-0"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-b border-line px-4 pt-3.5 pb-2.5">
        <b className="text-small font-medium">Goals</b>
        <span
          aria-hidden="true"
          className="inline-flex items-center gap-1.5 text-small font-medium underline decoration-line-strong underline-offset-4"
        >
          Change
          <ArrowGlyph />
        </span>
      </div>
      <ul>
        {GOALS.map(([name, current, goal]) => (
          <li
            key={name}
            className="flex items-baseline justify-between gap-4 border-b border-line px-4 py-2.5 text-small"
          >
            {name}
            <Mono className="text-muted">
              {current} →{" "}
              <b className="text-card-title font-medium text-ink">{goal}</b>
            </Mono>
          </li>
        ))}
      </ul>
      <p className="px-4 pt-3.5 pb-1.5 text-small font-medium">
        Linked accounts
      </p>
      <ul className="grid gap-2 pb-4">
        {ACCOUNTS.map(([site, name, when, note]) => (
          <Account key={site} site={site} name={name} when={when} note={note} />
        ))}
      </ul>
    </Card>
  );
}
