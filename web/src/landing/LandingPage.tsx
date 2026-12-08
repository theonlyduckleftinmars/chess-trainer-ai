import { Link } from "@tanstack/react-router";
import { PageHeading } from "@/components/PageHeading";
import { Button } from "@/components/ui/button";

export function LandingPage() {
  return (
    <>
      <PageHeading title="Chess Coach">
        Review your games against your own goal
      </PageHeading>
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
