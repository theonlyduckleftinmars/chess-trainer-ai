export function BoardRoom({
  caption,
  failed = false,
}: {
  caption: string;
  failed?: boolean;
}) {
  return (
    <div className="grid gap-3">
      <div className="grid aspect-square place-items-center rounded-board border-2 border-board-frame bg-sq-light p-6 text-center text-board-frame">
        {failed && <p>The board did not load.</p>}
      </div>
      <p
        aria-hidden="true"
        className="border-t border-current pt-2 text-sm leading-snug"
      >
        {caption}
      </p>
    </div>
  );
}
