import { Link } from "@tanstack/react-router";
import { PageHeading } from "@/components/PageHeading";
import { Button } from "@/components/ui/button";
import { APP_NAME } from "@/lib/appName";
import { useShownOnce } from "@/lib/useShownOnce";

const accountDeleted = "Your account and data were deleted.";

export function LandingPage() {
  const deleted = useShownOnce("accountDeleted");

  return (
    <>
      <PageHeading title={APP_NAME}>
        Review your games against your own goal
      </PageHeading>
      {deleted && (
        <p role="status" className="mb-4">
          {accountDeleted}
        </p>
      )}
      <p className="mb-6">
        Import your chess.com or Lichess games and see the mistakes that matter
        at the rating you&apos;re aiming for.
      </p>
      <Button asChild size="lg">
        <Link to="/sign-up">Create a free account</Link>
      </Button>
      <ol className="mt-8 list-inside list-decimal space-y-1">
        <li>Link your account</li>
        <li>Set a goal</li>
        <li>Review your games</li>
      </ol>
    </>
  );
}
