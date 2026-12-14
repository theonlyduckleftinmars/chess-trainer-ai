import type { ReactNode, Ref } from "react";
import { PageHeading } from "@/components/PageHeading";
import { Button } from "@/components/ui/button";
import { BackLink } from "@/review/BackLink";

export function SessionFrame({
  title,
  documentTitle,
  meta,
  hud,
  board,
  onEnd,
  ref,
}: {
  title: string;
  documentTitle?: string;
  meta: string;
  hud: ReactNode;
  board: ReactNode;
  onEnd: () => void;
  ref?: Ref<HTMLDivElement>;
}) {
  return (
    <div ref={ref} className="grid max-sm:-mx-2 max-sm:-mt-5 sm:gap-2">
      <div>
        <BackLink to="/board-vision" className="text-ink">
          Board vision
        </BackLink>
      </div>
      <div className="grid gap-6 max-lg:max-w-140 max-sm:gap-2 lg:grid-cols-[minmax(0,35rem)_minmax(0,1fr)] lg:grid-rows-[auto_auto_1fr] lg:items-start lg:gap-x-12">
        <div className="lg:col-start-2 lg:row-start-1">
          <PageHeading className="mb-0" title={documentTitle}>
            {title}
          </PageHeading>
          <p className="mt-2 text-muted max-sm:mt-1 max-sm:text-small">
            {meta}
          </p>
        </div>
        <div className="lg:col-start-2 lg:row-start-2">{hud}</div>
        <div className="lg:col-start-1 lg:row-span-3 lg:row-start-1">
          {board}
        </div>
        <div className="lg:col-start-2 lg:row-start-3">
          <Button variant="secondary" className="-ml-2" onClick={onEnd}>
            End session
          </Button>
        </div>
      </div>
    </div>
  );
}
