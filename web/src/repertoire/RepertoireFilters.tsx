import { useNavigate } from "@tanstack/react-router";
import { SelectField } from "@/components/SelectField";
import {
  repertoireFilterSchema,
  type RepertoireFilter,
} from "@/lib/gameFilter";
import { sites, siteNames, timeClasses, timeClassLabel } from "@/lib/vocab";

const select =
  "h-11 w-full rounded-[3px] border border-input bg-background px-3 text-base text-foreground focus-visible:outline-2 focus-visible:outline-offset-2";

export function RepertoireFilters({ filter }: { filter: RepertoireFilter }) {
  const navigate = useNavigate({ from: "/repertoire" });

  function change(key: keyof RepertoireFilter, value: string) {
    const next = repertoireFilterSchema.parse({
      ...filter,
      [key]: value || undefined,
    });
    void navigate({ search: next, replace: true });
  }

  return (
    <div className="grid gap-4 sm:grid-cols-[repeat(2,minmax(0,14rem))]">
      <SelectField
        label="Site"
        className={select}
        value={filter.site ?? ""}
        onChange={(event) => change("site", event.target.value)}
        options={[
          { value: "", label: "All sites" },
          ...sites.map((site) => ({ value: site, label: siteNames[site] })),
        ]}
      />
      <SelectField
        label="Time control"
        className={select}
        value={filter.time_class ?? ""}
        onChange={(event) => change("time_class", event.target.value)}
        options={[
          { value: "", label: "All time controls" },
          ...timeClasses.map((timeClass) => ({
            value: timeClass,
            label: timeClassLabel(filter.site, timeClass),
          })),
        ]}
      />
    </div>
  );
}
