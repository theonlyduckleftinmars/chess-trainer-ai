import { cn } from "@/lib/utils";

const bar = "block bg-border";
const ROWS = [0, 1, 2];
const TABLE_ROWS = [0, 1];

export function RowsSkeleton() {
  return (
    <ul aria-hidden="true" className="border-t border-line">
      {ROWS.map((row) => (
        <li
          key={row}
          className="flex h-12 items-center gap-4 border-b border-line px-4 last:border-b-0 sm:px-6"
        >
          <span className={cn(bar, "h-5 w-8 md:w-10")} />
          <span className={cn(bar, "h-4 w-40 max-w-[60%]")} />
        </li>
      ))}
    </ul>
  );
}

export function TablesSkeleton({ count }: { count: number }) {
  return (
    <div aria-hidden="true" className="grid gap-12">
      {Array.from({ length: count }, (_, table) => (
        <div key={table} className="grid gap-3">
          <span className={cn(bar, "h-5 w-32")} />
          <div className="border-t border-line-strong">
            <div className="h-8 border-b border-line-strong" />
            {TABLE_ROWS.map((row) => (
              <div
                key={row}
                className="flex h-11 items-center gap-4 border-b px-2"
              >
                <span className={cn(bar, "h-4 w-32 max-w-[40%]")} />
                <span className={cn(bar, "h-4 w-12")} />
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
