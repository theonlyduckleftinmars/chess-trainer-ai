import { Link, Outlet, useLocation } from "@tanstack/react-router";
import { useUserId } from "@/auth/session";
import { PageHeading } from "@/components/PageHeading";
import { UserChanging } from "@/components/UserChanging";
import { textLink } from "@/lib/utils";

export function SignedInOnly() {
  const userId = useUserId();
  const href = useLocation({ select: (location) => location.href });

  if (userId === undefined) return <UserChanging />;
  if (userId === null) {
    return (
      <>
        <PageHeading>You are signed out</PageHeading>
        <Link to="/sign-in" search={{ redirect: href }} className={textLink}>
          Sign in again to continue
        </Link>
      </>
    );
  }
  return <Outlet key={userId} />;
}
