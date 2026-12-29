"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { DIMENSIONS, filtersOf, parseMetadata, RANGES, rangeOf, withParam } from "@/lib/filters";
import { useSuggestions } from "@/lib/suggestions";

export function FilterBar() {
  const search = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();
  const set = (name: string, value: string | null) =>
    router.replace(pathname + withParam(search, name, value), { scroll: false });

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Select
        aria-label="Time range"
        className="w-auto"
        value={rangeOf(search).value}
        onChange={(event) => set("range", event.target.value)}
      >
        {RANGES.map(({ value, label }) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </Select>
      <AddFilter onAdd={set} />
      {filtersOf(search).map(({ name, label, value }) => (
        <span
          key={name}
          className="inline-flex max-w-full items-center gap-1 rounded-md bg-accent py-1 pr-1 pl-2.5 text-xs"
        >
          <span className="text-muted-foreground">{label}:</span>
          <span className="truncate">{value}</span>
          <button
            type="button"
            aria-label={`Remove filter ${label}: ${value}`}
            className="rounded px-1.5 py-0.5 text-sm leading-none text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
            onClick={() => set(name, null)}
          >
            ×
          </button>
        </span>
      ))}
    </div>
  );
}

function AddFilter({ onAdd }: { onAdd: (name: string, value: string) => void }) {
  const [dimension, setDimension] = useState("model");
  const [value, setValue] = useState("");
  const [error, setError] = useState(false);
  const suggestions = useSuggestions(dimension);
  const listId = useId();
  const isMetadata = dimension === "metadata";

  function submit(event: FormEvent) {
    event.preventDefault();
    const filter = isMetadata ? parseMetadata(value) : { name: dimension, value: value.trim() };
    if (!filter?.value) return setError(true);
    setError(false);
    setValue("");
    onAdd(filter.name, filter.value);
  }

  return (
    <form onSubmit={submit} className="flex min-w-0 items-center gap-2">
      <Select
        aria-label="Filter by"
        className="w-auto"
        value={dimension}
        onChange={(event) => {
          setDimension(event.target.value);
          setValue("");
          setError(false);
        }}
      >
        {DIMENSIONS.map(({ name, label }) => (
          <option key={name} value={name}>
            {label}
          </option>
        ))}
        <option value="metadata">Metadata</option>
      </Select>
      {dimension === "status" ? (
        <Select
          aria-label="Value"
          className="w-36"
          value=""
          onChange={(event) => onAdd("status", event.target.value)}
        >
          <option value="" disabled>
            Choose…
          </option>
          <option value="success">success</option>
          <option value="error">error</option>
        </Select>
      ) : (
        <>
          <Input
            aria-label="Value"
            aria-invalid={error || undefined}
            className="w-44 min-w-0"
            placeholder={isMetadata ? "key=value" : "Exact value"}
            maxLength={256}
            list={listId}
            value={value}
            onChange={(event) => setValue(event.target.value)}
          />
          <datalist id={listId}>
            {suggestions.map((suggestion) => (
              <option key={suggestion} value={suggestion} />
            ))}
          </datalist>
          <Button type="submit" variant="outline">
            Filter
          </Button>
        </>
      )}
    </form>
  );
}
