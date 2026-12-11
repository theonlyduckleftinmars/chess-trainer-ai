import { Link } from "@tanstack/react-router";
import { PageHeading } from "@/components/PageHeading";
import { rowLink } from "@/components/printStyles";

export function NotFoundPage() {
  return (
    <>
      <PageHeading>Page not found</PageHeading>
      <p>
        <Link to="/" className={rowLink}>
          Go to the home page
        </Link>
      </p>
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
