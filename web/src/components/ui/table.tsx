import * as React from "react";
import { cn, focusRing } from "@/lib/utils";

function Table({
  className,
  ...props
}: React.ComponentProps<"table"> & { "aria-labelledby": string }) {
  return (
    <div
      data-slot="table-container"
      role="region"
      tabIndex={0}
      aria-labelledby={props["aria-labelledby"]}
      className={cn("relative w-full overflow-x-auto pb-1", focusRing)}
    >
      <table
        data-slot="table"
        className={cn(
          "w-full caption-bottom text-xs min-[360px]:text-sm",
          className,
        )}
        {...props}
      />
    </div>
  );
}

function TableHeader({ className, ...props }: React.ComponentProps<"thead">) {
  return (
    <thead
      data-slot="table-header"
      className={cn(
        "border-t border-line-strong [&_tr]:border-b [&_tr]:border-line-strong",
        className,
      )}
      {...props}
    />
  );
}

function TableBody({ className, ...props }: React.ComponentProps<"tbody">) {
  return (
    <tbody
      data-slot="table-body"
      className={cn("[@media(hover:hover)]:[&_tr:hover]:bg-accent", className)}
      {...props}
    />
  );
}

function TableRow({ className, ...props }: React.ComponentProps<"tr">) {
  return (
    <tr
      data-slot="table-row"
      className={cn("border-b transition-colors", className)}
      {...props}
    />
  );
}

function TableHead({ className, ...props }: React.ComponentProps<"th">) {
  return (
    <th
      data-slot="table-head"
      className={cn(
        "px-2 py-2 max-md:px-1 max-[374px]:not-first:px-0.5 text-left align-bottom leading-tight font-medium whitespace-nowrap text-muted",
        className,
      )}
      {...props}
    />
  );
}

function TableCell({ className, ...props }: React.ComponentProps<"td">) {
  return (
    <td
      data-slot="table-cell"
      className={cn(
        "h-11 px-2 py-0 max-md:px-1 max-[374px]:not-first:px-0.5 align-middle whitespace-nowrap",
        className,
      )}
      {...props}
    />
  );
}

export { Table, TableHeader, TableBody, TableRow, TableHead, TableCell };
