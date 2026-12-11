import { SelectField } from "@/components/SelectField";
import { puzzleFilterSchema, type PuzzleFilter } from "@/lib/puzzles";
import { mistakeTypes, phases } from "@/lib/vocab";
import { phaseNames, typeNames } from "@/weaknesses/labels";

export function PuzzleFilters({
  filter,
  onChange,
}: {
  filter: PuzzleFilter;
  onChange: (next: PuzzleFilter) => void;
}) {
  function change(key: keyof PuzzleFilter, value: string) {
    onChange(
      puzzleFilterSchema.parse({ ...filter, [key]: value || undefined }),
    );
  }

  return (
    <div className="grid gap-4 sm:grid-cols-[repeat(2,minmax(0,16rem))]">
      <SelectField
        label="What went wrong"
        value={filter.type ?? ""}
        onChange={(event) => change("type", event.target.value)}
        options={[
          { value: "", label: "Anything" },
          ...mistakeTypes.map((type) => ({
            value: type,
            label: typeNames[type],
          })),
        ]}
      />
      <SelectField
        label="Phase of the game"
        value={filter.phase ?? ""}
        onChange={(event) => change("phase", event.target.value)}
        options={[
          { value: "", label: "Any phase" },
          ...phases.map((phase) => ({
            value: phase,
            label: phaseNames[phase],
          })),
        ]}
      />
    </div>
  );
}
