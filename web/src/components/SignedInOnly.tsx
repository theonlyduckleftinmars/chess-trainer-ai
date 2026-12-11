import { Link, Outlet, useLocation } from "@tanstack/react-router";
import { useUserId } from "@/auth/session";
import { PageHeading } from "@/components/PageHeading";
import { rowLink } from "@/components/printStyles";
import { UserChanging } from "@/components/UserChanging";

export function SignedInOnly() {
  const userId = useUserId();
  const href = useLocation({ select: (location) => location.href });

  if (userId === undefined) return <UserChanging />;
  if (userId === null) {
    return (
      <>
        <PageHeading>You are signed out</PageHeading>
        <p>
          <Link to="/sign-in" search={{ redirect: href }} className={rowLink}>
            Sign in again to continue
          </Link>
        </p>
      </>
    );
  }
  return <Outlet key={userId} />;
}
