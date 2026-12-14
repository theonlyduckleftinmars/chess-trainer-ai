import { Link } from "@tanstack/react-router";
import { cn, focusRing } from "@/lib/utils";
import { PageHeading } from "./PageHeading";

const tab = cn(
  focusRing,
  "relative inline-flex min-h-11 items-center text-body font-medium text-muted hover:text-ink",
  "after:absolute after:inset-x-0 after:-bottom-px after:hidden after:h-0.5 after:bg-ink aria-[current=page]:text-ink aria-[current=page]:after:block",
);

export function TrainHeader({ title }: { title: string }) {
  return (
    <>
      <p className="mb-1 text-small font-medium text-muted max-sm:hidden">
        Train
      </p>
      <PageHeading className="mb-2 max-sm:sr-only lg:mb-4">{title}</PageHeading>
      <nav
        aria-label="Train sections"
        className="mb-3 flex gap-8 border-b border-line sm:mb-4"
      >
        <Link to="/puzzles" className={tab}>
          Puzzles
        </Link>
        <Link to="/board-vision" className={tab}>
          Board vision
        </Link>
      </nav>
    </>
  );
}
