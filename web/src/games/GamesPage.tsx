import { passwordChanged } from "@/auth/messages";
import { PageHeading } from "@/components/PageHeading";
import { useShownOnce } from "@/lib/useShownOnce";

export function GamesPage() {
  const changed = useShownOnce("passwordChanged");

  return (
    <>
      <PageHeading>Your games</PageHeading>
      {changed && <p role="status">{passwordChanged}</p>}
    </>
  );
}
