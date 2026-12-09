import { Button } from "@/components/ui/button";

const STEP = "h-11 min-w-11";

export function Controls({
  position,
  last,
  onSelect,
  onFlip,
}: {
  position: number;
  last: number;
  onSelect: (position: number) => void;
  onFlip: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button
        variant="outline"
        className={STEP}
        aria-label="Go to the start"
        disabled={position === 0}
        onClick={() => onSelect(0)}
      >
        |&lt;
      </Button>
      <Button
        variant="outline"
        className={STEP}
        aria-label="Previous move"
        disabled={position === 0}
        onClick={() => onSelect(position - 1)}
      >
        &lt;
      </Button>
      <Button
        variant="outline"
        className={STEP}
        aria-label="Next move"
        disabled={position === last}
        onClick={() => onSelect(position + 1)}
      >
        &gt;
      </Button>
      <Button
        variant="outline"
        className={STEP}
        aria-label="Go to the end"
        disabled={position === last}
        onClick={() => onSelect(last)}
      >
        &gt;|
      </Button>
      <Button variant="outline" className="h-11" onClick={onFlip}>
        Flip
      </Button>
    </div>
  );
}
