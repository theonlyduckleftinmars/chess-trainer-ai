import { act, fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { Button } from "./button";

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
