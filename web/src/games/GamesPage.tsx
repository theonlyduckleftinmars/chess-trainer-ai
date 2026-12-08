import { useLocation } from "@tanstack/react-router";
import { passwordChanged } from "@/auth/messages";
import { PageHeading } from "@/components/PageHeading";

export function GamesPage() {
  const changed = useLocation({ select: (l) => l.state.passwordChanged });

  return (
    <>
      <PageHeading>Your games</PageHeading>
      {changed && <p role="status">{passwordChanged}</p>}
    </>
  );
}
