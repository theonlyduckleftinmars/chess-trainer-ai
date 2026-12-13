import { useId } from "react";
import { Card } from "@/components/Card";
import { sectionTitle } from "@/components/printStyles";
import { useMoveList } from "@/lib/useMoveList";

export function AccessibilitySection() {
  const [listed, setListed] = useMoveList();
  const detail = useId();

  return (
    <Card
      as="section"
      aria-labelledby="accessibility-heading"
      className="grid gap-4"
    >
      <h2 id="accessibility-heading" className={sectionTitle}>
        Accessibility
      </h2>
      <div className="grid gap-1">
        <label className="flex min-h-11 items-center gap-3 font-medium">
          <input
            type="checkbox"
            checked={listed}
            aria-describedby={detail}
            className="size-5 shrink-0 accent-cobalt focus-visible:outline-2 focus-visible:outline-offset-2"
            onChange={(event) => setListed(event.target.checked)}
          />
          Choose puzzle moves from a list
        </label>
        <p id={detail} className="pl-8 text-sm text-muted-foreground">
          Saved in this browser only.
        </p>
      </div>
    </Card>
  );
}
