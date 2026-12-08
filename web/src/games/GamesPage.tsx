import { useLocation } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { passwordChanged } from "@/auth/messages";
import { PageHeading } from "@/components/PageHeading";

export function GamesPage() {
  const arrivedWith = useLocation({ select: (l) => l.state.passwordChanged });
  const [changed] = useState(arrivedWith);

  useEffect(() => {
    if (changed) {
      window.history.replaceState(
        { ...window.history.state, passwordChanged: false },
        "",
      );
    }
  }, [changed]);

  return (
    <>
      <PageHeading>Your games</PageHeading>
      {changed && <p role="status">{passwordChanged}</p>}
    </>
  );
}
