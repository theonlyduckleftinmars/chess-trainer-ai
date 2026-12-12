import type { Ref } from "react";
import { SelectField } from "@/components/SelectField";
import {
  repertoireFilterSchema,
  type RepertoireFilter,
} from "@/lib/gameFilter";
import { sites, siteNames, timeClasses, timeClassLabel } from "@/lib/vocab";

export function SiteFilters({
  filter,
  onChange,
  ref,
}: {
  filter: RepertoireFilter;
  onChange: (next: RepertoireFilter) => void;
  ref?: Ref<HTMLDivElement>;
}) {
  function change(key: keyof RepertoireFilter, value: string) {
    onChange(
      repertoireFilterSchema.parse({ ...filter, [key]: value || undefined }),
    );
  }

  return (
    <div
      ref={ref}
      className="grid gap-4 sm:grid-cols-[repeat(2,minmax(0,14rem))]"
    >
      <SelectField
        label="Site"
        value={filter.site ?? ""}
        onChange={(event) => change("site", event.target.value)}
        options={[
          { value: "", label: "All sites" },
          ...sites.map((site) => ({ value: site, label: siteNames[site] })),
        ]}
      />
      <SelectField
        label="Time control"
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
