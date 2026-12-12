import { ChevronDown } from "lucide-react";
import { useId, type ComponentProps } from "react";
import { fieldLabel } from "@/components/printStyles";
import { Label } from "@/components/ui/label";
import { cn, focusRing } from "@/lib/utils";

export function SelectField({
  label,
  options,
  ...select
}: {
  label: string;
  options: readonly { value: string; label: string }[];
} & ComponentProps<"select">) {
  const id = useId();

  return (
    <div className="grid gap-2">
      <Label htmlFor={id} className={fieldLabel}>
        {label}
      </Label>
      <div className="relative">
        <select
          id={id}
          className={cn(
            "h-11 w-full appearance-none rounded-sm border border-line-strong bg-paper pr-10 pl-3 text-base text-ink",
            focusRing,
          )}
          {...select}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <ChevronDown
          aria-hidden="true"
          strokeWidth={1.75}
          className="pointer-events-none absolute top-1/2 right-3 size-5 -translate-y-1/2 text-muted"
        />
      </div>
    </div>
  );
}
