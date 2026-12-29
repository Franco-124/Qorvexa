"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { errorMessage, fieldErrors } from "@/lib/api";
import { formatDateTime, trimDecimal } from "@/lib/format";
import { useAddPrice, type PriceRecord, type Prices } from "@/lib/pricing";

import { PRICE_FIELDS, toLocalInput, toNewPrice } from "./new-price";

type Errors = Record<string, string>;

export function AddPriceForm({ base, onClose }: { base?: PriceRecord; onClose: () => void }) {
  const add = useAddPrice();
  const [now] = useState(() => toLocalInput(new Date()));
  const [long, setLong] = useState(Boolean(base?.long_context));
  const errors = fieldErrors(add.error);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    add.mutate(toNewPrice(new FormData(event.currentTarget), base));
  }

  if (add.data) {
    return (
      <div role="status" className="flex flex-wrap items-center gap-4 rounded-lg border p-4 text-sm">
        <p>
          {add.data.model} has a new price from {formatDateTime(add.data.effective_from)}.
        </p>
        <Button variant="outline" size="sm" onClick={onClose}>
          Close
        </Button>
      </div>
    );
  }
  return (
    <form onSubmit={submit} className="max-w-3xl space-y-5 rounded-lg border bg-card p-4">
      <h2 className="font-semibold">{base ? `New price for ${base.model}` : "Add a model"}</h2>
      <div className="grid gap-4 sm:grid-cols-2">
        {!base && (
          <>
            <Field
              label="Provider"
              name="provider"
              required
              autoFocus
              pattern="[a-z0-9][a-z0-9._\-]{0,63}"
              hint="As the SDK sends it, for example openai."
              error={errors.provider}
            />
            <Field label="Model" name="model" required maxLength={128} error={errors.model} />
          </>
        )}
        <Field
          label="Other names of the model"
          name="aliases"
          autoFocus={Boolean(base)}
          defaultValue={base?.aliases.join(", ")}
          hint="Separated by commas."
          error={errors.aliases}
        />
        <Field
          label="In effect from"
          name="effective_from"
          type="datetime-local"
          required
          defaultValue={now}
          hint="In your time zone. Calls that started before keep their price."
          error={errors.effective_from}
        />
        <Field
          label="Source"
          name="source"
          required
          maxLength={256}
          hint="Where the price comes from, for example a link."
          error={errors.source}
        />
      </div>
      <PriceFields
        legend="US dollars per million tokens"
        prefix="prices_per_million"
        values={base?.prices_per_million}
        errors={errors}
      />
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          className="size-4 accent-primary"
          checked={long}
          onChange={(event) => setLong(event.target.checked)}
        />
        Long calls have other prices
      </label>
      {long && (
        <>
          <Field
            label="Above this number of input tokens"
            name="long_context.above_input_tokens"
            type="number"
            min={1}
            required
            defaultValue={base?.long_context?.above_input_tokens}
            error={errors["long_context.above_input_tokens"]}
          />
          <PriceFields
            legend="US dollars per million tokens of a long call"
            prefix="long_context.prices_per_million"
            values={base?.long_context?.prices_per_million}
            errors={errors}
          />
        </>
      )}
      {add.error && (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(add.error)}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={add.isPending}>
          {add.isPending ? "Adding…" : "Add price"}
        </Button>
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

type PriceFieldsProps = { legend: string; prefix: string; values?: Prices; errors: Errors };

function PriceFields({ legend, prefix, values, errors }: PriceFieldsProps) {
  return (
    <fieldset className="space-y-3">
      <legend className="text-sm text-muted-foreground">{legend}</legend>
      <div className="grid gap-4 sm:grid-cols-4">
        {PRICE_FIELDS.map(({ field, label, required }) => (
          <Field
            key={field}
            label={label}
            name={`${prefix}.${field}`}
            inputMode="decimal"
            pattern="\d{1,9}(\.\d{1,9})?"
            title="A number with up to 9 decimals, such as 0.25"
            required={required}
            defaultValue={trimDecimal(values?.[field] ?? "")}
            hint={required ? undefined : "Empty if unknown."}
            error={errors[`${prefix}.${field}`]}
          />
        ))}
      </div>
    </fieldset>
  );
}
