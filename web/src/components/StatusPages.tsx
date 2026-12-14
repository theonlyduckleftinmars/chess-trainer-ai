import { Link } from "@tanstack/react-router";
import { PageHeading } from "@/components/PageHeading";
import { ArrowGlyph, Button } from "@/components/ui/button";

export function NotFoundPage() {
  return (
    <>
      <PageHeading>Page not found</PageHeading>
      <Button asChild variant="secondary" className="-ml-2">
        <Link to="/">
          Go to the home page
          <ArrowGlyph />
        </Link>
      </Button>
    </>
  );
}

export function ErrorPage() {
  return (
    <>
      <PageHeading>Something went wrong</PageHeading>
      <p>Reload the page to try again.</p>
    </>
  );
}
