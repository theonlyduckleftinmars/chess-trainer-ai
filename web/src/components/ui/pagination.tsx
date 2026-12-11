import { Link, type LinkComponentProps } from "@tanstack/react-router";
import { ChevronLeft, ChevronRight } from "lucide-react";
import * as React from "react";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

function Pagination({
  className,
  ...props
}: React.ComponentProps<"nav"> & { "aria-label": string }) {
  return (
    <nav
      data-slot="pagination"
      className={cn("w-full", className)}
      {...props}
    />
  );
}

function PaginationContent({
  className,
  ...props
}: React.ComponentProps<"ul">) {
  return (
    <ul
      data-slot="pagination-content"
      className={cn(
        "grid grid-cols-2 items-center gap-x-2 gap-y-2 sm:grid-cols-[auto_1fr_auto]",
        className,
      )}
      {...props}
    />
  );
}

function PaginationItem({ ...props }: React.ComponentProps<"li">) {
  return <li data-slot="pagination-item" {...props} />;
}

const linkLook = cn(
  buttonVariants({ variant: "outline" }),
  "h-auto min-h-11 gap-1 bg-paper px-4 font-semibold shadow-none hover:border-spot",
  "aria-disabled:pointer-events-auto aria-disabled:cursor-not-allowed aria-disabled:border aria-disabled:border-border aria-disabled:bg-transparent aria-disabled:text-muted-foreground aria-disabled:opacity-100 aria-disabled:hover:border-border",
);

type PaginationLinkProps = Omit<LinkComponentProps<"a">, "children"> & {
  disabled?: boolean;
  children: React.ReactNode;
};

function PaginationLink({
  className,
  disabled,
  children,
  ...props
}: PaginationLinkProps) {
  const look = cn(linkLook, className);
  if (disabled) {
    return (
      <a
        role="link"
        aria-disabled="true"
        aria-label={props["aria-label"]}
        data-slot="pagination-link"
        className={look}
      >
        {children}
      </a>
    );
  }
  return (
    <Link
      activeOptions={{ exact: true }}
      data-slot="pagination-link"
      className={look}
      {...props}
    >
      {children}
    </Link>
  );
}

type EdgeLinkProps = Omit<PaginationLinkProps, "children">;

function PaginationPrevious(props: EdgeLinkProps) {
  return (
    <PaginationLink aria-label="Go to previous page" {...props}>
      <ChevronLeft aria-hidden="true" />
      <span>Previous</span>
    </PaginationLink>
  );
}

function PaginationNext(props: EdgeLinkProps) {
  return (
    <PaginationLink aria-label="Go to next page" {...props}>
      <span>Next</span>
      <ChevronRight aria-hidden="true" />
    </PaginationLink>
  );
}

export {
  Pagination,
  PaginationContent,
  PaginationItem,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
};
