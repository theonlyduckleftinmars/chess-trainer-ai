import { Link } from "@tanstack/react-router";
import { PageHeading } from "@/components/PageHeading";
import { textLink } from "@/lib/utils";

export function NotFoundPage() {
  return (
    <>
      <PageHeading>Page not found</PageHeading>
      <Link to="/" className={textLink}>
        Go to the home page
      </Link>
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
