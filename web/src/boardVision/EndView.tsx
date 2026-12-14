import { Link } from "@tanstack/react-router";
import { Card } from "@/components/Card";
import { Mono } from "@/components/Mono";
import { PageHeading } from "@/components/PageHeading";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { APP_NAME } from "@/lib/appName";
import { BackLink } from "@/review/BackLink";
import { StateChip } from "./Glyphs";
import { sessionAfter } from "./mastery";
import { isMixed } from "./session/queues";
import { plural, type SessionResult } from "./session/result";
import { SaveStatus } from "./SaveStatus";
import { useBoardVisionProgress } from "./useBoardVisionProgress";

const cardTitle = "text-card-title lg:text-[1.25rem]";
const MOVES = [
  ["mastered", "Mastered"],
  ["known", "Now known"],
  ["learning", "Now learning"],
] as const;

function headingOf(result: SessionResult) {
  if (result.early) return "Session ended.";
  return result.session === "check" ? "Check done." : "Session done.";
}

function MovedUp({ result }: { result: SessionResult }) {
  const rows = MOVES.filter(([state]) => result.up[state].length > 0);
  const play = result.session === "play";
  return (
    <Card as="section" aria-labelledby="moved-up" className="mt-8">
      <h2 id="moved-up" className={cardTitle}>
        What moved up
      </h2>
      {rows.length > 0 ? (
        <ul className="mt-3">
          {rows.map(([state, name]) => (
            <li
              key={state}
              className="grid grid-cols-[1.75rem_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5 border-t border-line py-3.5"
            >
              <StateChip state={state} />
              <span className="font-medium">{name}</span>
              <span className="text-small text-muted">
                {result.up[state].length}
              </span>
              {play ? (
                <span className="col-span-2 col-start-2 leading-normal [overflow-wrap:anywhere]">
                  {result.up[state].join(", ")}
                </span>
              ) : (
                <Mono className="col-span-2 col-start-2 text-[0.9375rem] leading-normal [overflow-wrap:anywhere]">
                  {result.up[state].join(", ")}
                </Mono>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-muted">
          Nothing moved up this time. Quick right answers move a{" "}
          {play ? "kind of move" : "square"} up.
        </p>
      )}
    </Card>
  );
}

function Review({ result }: { result: SessionResult }) {
  const mixed = isMixed(result.session);
  const { review } = result;
  const play = result.session === "play";
  return (
    <Card as="section" aria-labelledby="review" className="mt-6">
      <div className="flex items-baseline justify-between gap-4">
        <h2 id="review" className={cardTitle}>
          {mixed ? "Back into practice" : "Needs review"}
        </h2>
        {review.length > 0 && (
          <span className="text-small whitespace-nowrap text-muted">
            {play
              ? plural(review.length, "move", "moves")
              : plural(review.length, "square", "squares")}
          </span>
        )}
      </div>
      {review.length > 0 && (
        <Mono className="mt-2 block text-[0.9375rem] leading-normal [overflow-wrap:anywhere]">
          {review.join(", ")}
        </Mono>
      )}
      <p className="mt-3 text-muted">
        {review.length === 0
          ? "Nothing missed. Every answer was right."
          : mixed
            ? "They go back into their step until you master them again."
            : "Missed ones come back sooner, starting with your next session."}
      </p>
    </Card>
  );
}

function NextSession({ result }: { result: SessionResult }) {
  return (
    <Card as="section" aria-labelledby="next-session" className="mt-6">
      <h2 id="next-session" className={cardTitle}>
        Next session
      </h2>
      <p className="mt-2">{result.nextLine}</p>
      {result.why && <p className="mt-3 text-muted">{result.why}</p>}
    </Card>
  );
}

export function EndView({ result }: { result: SessionResult }) {
  const heading = headingOf(result);
  const { progress, today } = useBoardVisionProgress();
  const again = sessionAfter(
    progress,
    result.session === "check" ? "mix" : result.session,
    today,
  );
  return (
    <div>
      <BackLink to="/board-vision" className="text-ink">
        Board vision
      </BackLink>
      <p className="mt-4 text-muted">
        {result.title}. {result.right} of {result.answered} right.
      </p>
      <PageHeading
        className="mt-1 mb-0"
        title={`${heading.replace(/\.$/, "")} | ${APP_NAME}`}
      >
        {heading}
      </PageHeading>
      <MovedUp result={result} />
      <Review result={result} />
      <NextSession result={result} />
      <div className="mt-8 flex flex-wrap items-center gap-x-4 gap-y-3 max-sm:flex-col max-sm:items-stretch">
        <Button asChild>
          <Link to="/board-vision">
            Back to Board vision
            <ArrowGlyph />
          </Link>
        </Button>
        {again && (
          <Button
            asChild
            variant="secondary"
            className="max-sm:-ml-2 max-sm:self-start"
          >
            <Link to="/board-vision/session/$step" params={{ step: again }}>
              Another session
              <ArrowGlyph />
            </Link>
          </Button>
        )}
      </div>
      <div className="mt-4 empty:hidden">
        <SaveStatus showSaved />
      </div>
    </div>
  );
}
