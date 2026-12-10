import { Link } from "@tanstack/react-router";
import { PageHeading } from "@/components/PageHeading";
import { Button } from "@/components/ui/button";
import { APP_NAME } from "@/lib/appName";
import { useShownOnce } from "@/lib/useShownOnce";
import { cn, frame } from "@/lib/utils";
import { Chapters, Contents } from "./Chapters";
import { Demo } from "./Demo";
import { coverLink, displayFigure } from "./styles";

const accountDeleted = "Your account and data were deleted.";
const titleClass =
  "mb-0 max-w-[11.5em] text-[clamp(3rem,8.2vw,6rem)] leading-[0.92] font-[850] tracking-[-0.005em] font-stretch-[62%] sm:text-[clamp(3rem,8.2vw,6rem)] lg:col-span-full";

function SignUp() {
  return (
    <Button asChild size="lg" className={coverLink}>
      <Link to="/sign-up">Create a free account</Link>
    </Button>
  );
}

export function LandingPage() {
  const deleted = useShownOnce("accountDeleted");

  return (
    <>
      <div className="bg-primary text-primary-foreground">
        <div
          className={cn(
            frame(true),
            "grid gap-x-6 gap-y-8 pt-6 pb-12 lg:grid-cols-12",
          )}
        >
          <PageHeading title={APP_NAME} className={titleClass}>
            Review your games against your own goal
          </PageHeading>
          {deleted && (
            <p
              role="status"
              className="w-fit rounded-[3px] border border-primary-foreground/60 px-4 py-3 lg:col-span-full"
            >
              {accountDeleted}
            </p>
          )}
          <div className="grid content-start justify-items-start gap-6 border-t-2 border-primary-foreground pt-4 lg:col-span-4">
            <p className="text-[1.375rem] leading-[1.35]">
              Import your chess.com or Lichess games and see the mistakes that
              matter at the rating you&apos;re aiming for.
            </p>
            <SignUp />
            <p className="text-sm text-on-spot-2">
              Free. Works with chess.com and Lichess.
            </p>
          </div>
          <Demo className="lg:col-span-8" />
        </div>
      </div>
      <Contents />
      <Chapters />
      <div className="bg-primary text-primary-foreground">
        <div
          className={cn(
            frame(true),
            "flex flex-wrap items-center justify-between gap-4 py-12 sm:py-16",
          )}
        >
          <p className={cn(displayFigure, "text-4xl")}>
            Free for chess.com and Lichess players.
          </p>
          <SignUp />
        </div>
      </div>
    </>
  );
}
