import type { NewPrice, PriceRecord, Prices } from "@/lib/pricing";

export const PRICE_FIELDS: { field: keyof Prices; label: string; required: boolean }[] = [
  { field: "input", label: "Input", required: true },
  { field: "output", label: "Output", required: true },
  { field: "cached_input", label: "Cached input", required: false },
  { field: "cache_write", label: "Cache write", required: false },
];

const text = (form: FormData, name: string) => String(form.get(name) ?? "").trim();

function readPrices(form: FormData, prefix: string): Prices {
  const optional = (field: keyof Prices) => text(form, `${prefix}.${field}`) || null;
  return {
    input: text(form, `${prefix}.input`),
    output: text(form, `${prefix}.output`),
    cached_input: optional("cached_input"),
    cache_write: optional("cache_write"),
  };
}

/** The request body. The fields of the form have the names that the API uses in its errors. */
export function toNewPrice(form: FormData, base?: PriceRecord): NewPrice {
  const threshold = text(form, "long_context.above_input_tokens");
  return {
    provider: base?.provider ?? text(form, "provider"),
    model: base?.model ?? text(form, "model"),
    aliases: text(form, "aliases")
      .split(",")
      .map((alias) => alias.trim())
      .filter(Boolean),
    prices_per_million: readPrices(form, "prices_per_million"),
    long_context: threshold
      ? {
          above_input_tokens: Number(threshold),
          prices_per_million: readPrices(form, "long_context.prices_per_million"),
        }
      : null,
    effective_from: new Date(text(form, "effective_from")).toISOString(),
    source: text(form, "source"),
  };
}

/** The value of a `datetime-local` input: the time of the browser, without a zone. */
export function toLocalInput(date: Date): string {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}
