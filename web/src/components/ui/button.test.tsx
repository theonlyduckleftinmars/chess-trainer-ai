import { act, fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { cn } from "@/lib/utils";
import { ArrowGlyph, Button, buttonVariants } from "./button";

function button() {
  return screen.getByRole("button") as HTMLButtonElement;
}

test("a button that is disabled while it has the focus keeps the focus and ignores clicks", () => {
  const onClick = vi.fn();
  const { rerender } = render(<Button onClick={onClick}>Sync</Button>);
  act(() => button().focus());

  rerender(
    <Button disabled onClick={onClick}>
      Sync
    </Button>,
  );

  expect(document.activeElement).toBe(button());
  expect(button().disabled).toBe(false);
  expect(button().getAttribute("aria-disabled")).toBe("true");
  fireEvent.click(button());
  expect(onClick).not.toHaveBeenCalled();
});

test("a disabled button that has the focus does not submit its form", () => {
  const onSubmit = vi.fn((event: { preventDefault: () => void }) =>
    event.preventDefault(),
  );
  const { rerender } = render(
    <form onSubmit={onSubmit}>
      <Button type="submit">Save</Button>
    </form>,
  );
  act(() => button().focus());
  rerender(
    <form onSubmit={onSubmit}>
      <Button type="submit" disabled>
        Save
      </Button>
    </form>,
  );

  fireEvent.click(button());

  expect(onSubmit).not.toHaveBeenCalled();
});

test("a button that is disabled without the focus is disabled", () => {
  render(<Button disabled>Sync</Button>);

  expect(button().disabled).toBe(true);
  expect(button().hasAttribute("aria-disabled")).toBe(false);
});

test("a disabled button becomes disabled for real when it loses the focus, and works again when enabled", () => {
  const onClick = vi.fn();
  const { rerender } = render(<Button onClick={onClick}>Sync</Button>);
  act(() => button().focus());
  rerender(
    <Button disabled onClick={onClick}>
      Sync
    </Button>,
  );

  act(() => button().blur());
  expect(button().disabled).toBe(true);
  expect(button().hasAttribute("aria-disabled")).toBe(false);

  rerender(<Button onClick={onClick}>Sync</Button>);
  fireEvent.click(button());
  expect(onClick).toHaveBeenCalledTimes(1);
});

test("an enabled button passes its focus and blur events on", () => {
  const onFocus = vi.fn();
  const onBlur = vi.fn();
  render(
    <Button onFocus={onFocus} onBlur={onBlur}>
      Sync
    </Button>,
  );

  act(() => button().focus());
  act(() => button().blur());

  expect(onFocus).toHaveBeenCalledTimes(1);
  expect(onBlur).toHaveBeenCalledTimes(1);
});

test("the primary is a cobalt fill, 44 px tall, with 24 px of padding and an 8 px radius", () => {
  render(<Button>Import my games</Button>);

  const classes = button().className;
  for (const wanted of ["bg-cobalt", "text-on-cobalt", "h-11", "px-6"]) {
    expect(classes).toContain(wanted);
  }
  expect(classes).toContain("rounded-sm");
  expect(classes).not.toContain("underline");
  expect(classes).not.toMatch(/shadow/);
});

test("the secondary is a text link at button height: ink text, a line-strong underline, 8 px of padding and no box", () => {
  render(<Button variant="secondary">Review</Button>);

  const classes = button().className;
  for (const wanted of [
    "h-11",
    "px-2",
    "text-ink",
    "underline",
    "decoration-line-strong",
    "underline-offset-4",
    "hover:decoration-current",
  ]) {
    expect(classes).toContain(wanted);
  }
  expect(classes).not.toMatch(/(?:^|\s)(?:bg-|border(?:\s|$)|shadow)/);
});

test("outline and secondary are the same look, so there are exactly two button looks", () => {
  expect(buttonVariants({ variant: "outline" })).toBe(
    buttonVariants({ variant: "secondary" }),
  );
  expect(buttonVariants({ variant: "outline" })).not.toBe(buttonVariants());
});

test("every variant and size is at least 44 px tall, so small buttons keep the 44 px rule", () => {
  for (const variant of [
    "default",
    "destructive",
    "outline",
    "secondary",
    "ghost",
    "link",
  ] as const) {
    for (const size of ["default", "sm", "lg", "icon"] as const) {
      expect(buttonVariants({ variant, size })).toMatch(
        /\b(?:h-11|h-12|size-11)\b/,
      );
    }
  }
});

test("a small primary keeps 16 px of padding and the 14 px text", () => {
  const classes = cn(buttonVariants({ size: "sm" }));

  expect(classes).toContain("px-4");
  expect(classes).not.toContain("px-6");
  expect(classes).toContain("text-sm");
});

test("the primary rises 1 px on a pointer and presses down, and neither moves with reduced motion", () => {
  const classes = buttonVariants();

  expect(classes).toContain(
    "motion-safe:pointer-fine:not-disabled:not-aria-disabled:hover:-translate-y-px",
  );
  expect(classes).toContain(
    "not-disabled:not-aria-disabled:active:translate-y-px",
  );
  expect(classes).toContain("motion-reduce:transition-none");
  expect(buttonVariants({ variant: "secondary" })).not.toContain(
    "-translate-y",
  );
});

test("a disabled button never darkens, rises or presses: those states belong to an enabled button alone", () => {
  const bare =
    /(?:^|\s)(?:hover:bg-|active:(?:translate|scale)|motion-safe:pointer-fine:hover:)/;

  for (const variant of [
    "default",
    "destructive",
    "secondary",
    "ghost",
  ] as const) {
    expect(buttonVariants({ variant })).not.toMatch(bare);
  }
  expect(buttonVariants()).toContain(
    "not-disabled:not-aria-disabled:hover:bg-cobalt-hover",
  );
  expect(buttonVariants({ variant: "destructive" })).toContain(
    "not-disabled:not-aria-disabled:hover:bg-error-ink/90",
  );
  expect(buttonVariants({ variant: "ghost" })).toContain(
    "not-disabled:not-aria-disabled:hover:bg-accent",
  );
  expect(buttonVariants({ variant: "secondary" })).toContain(
    "not-disabled:not-aria-disabled:hover:decoration-current",
  );
});

test("no hover state is gated on :enabled, which never matches a link, so a primary link keeps its hover background", () => {
  for (const variant of [
    "default",
    "destructive",
    "secondary",
    "ghost",
    "link",
  ] as const) {
    expect(buttonVariants({ variant })).not.toMatch(/(?:^|[\s:])enabled:/);
  }
  render(
    <Button asChild>
      <a href="/games">Open the review</a>
    </Button>,
  );

  const link = screen.getByRole("link", { name: "Open the review" });
  expect(link.className).toContain(
    "not-disabled:not-aria-disabled:hover:bg-cobalt-hover",
  );
  expect(link.className).toContain(
    "motion-safe:pointer-fine:not-disabled:not-aria-disabled:hover:-translate-y-px",
  );
});

test("a caller's own hover background replaces the primary's, so the landing's white button keeps its hover", () => {
  const classes = cn(
    buttonVariants(),
    "bg-(color:--on-band) not-disabled:not-aria-disabled:hover:bg-(color:--on-band)/90",
  );

  expect(classes).toContain(
    "not-disabled:not-aria-disabled:hover:bg-(color:--on-band)/90",
  );
  expect(classes).not.toContain("hover:bg-cobalt-hover");
});

test("a disabled button gets no hover background and no rise, even while it holds the focus", () => {
  const { rerender } = render(<Button disabled>Sync</Button>);
  const classes = button().className;

  expect(button().disabled).toBe(true);
  expect(classes).not.toMatch(/(?:^|\s)hover:bg-/);
  expect(classes).toContain("not-disabled:not-aria-disabled:hover:bg-");

  rerender(<Button>Sync</Button>);
  act(() => button().focus());
  rerender(<Button disabled>Sync</Button>);
  expect(button().getAttribute("aria-disabled")).toBe("true");
  expect(button().className).toContain("not-aria-disabled:hover:bg-");
});

test("every button shows the 2 px focus outline with a 2 px offset", () => {
  for (const variant of ["default", "secondary", "ghost"] as const) {
    const classes = buttonVariants({ variant });
    expect(classes).toContain("focus-visible:outline-2");
    expect(classes).toContain("focus-visible:outline-offset-2");
    expect(classes).not.toMatch(/\bring-/);
  }
});

test("a disabled button drops to 45 percent opacity", () => {
  render(<Button disabled>Sync</Button>);

  expect(button().className).toContain("disabled:opacity-45");
  expect(button().className).toContain("aria-disabled:opacity-45");
});

test("the arrow is drawn, hidden from screen readers and adds nothing to the button's name", () => {
  render(
    <Button>
      Open the review
      <ArrowGlyph />
    </Button>,
  );

  const arrow = button().querySelector("svg");
  expect(arrow?.getAttribute("aria-hidden")).toBe("true");
  expect(screen.getByRole("button", { name: "Open the review" })).toBeDefined();
});
