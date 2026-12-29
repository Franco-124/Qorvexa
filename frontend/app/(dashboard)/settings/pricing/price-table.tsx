import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { formatDateTime, formatPrice } from "@/lib/format";
import type { PriceRecord, Prices } from "@/lib/pricing";

const COLUMNS: { label: string; field: keyof Prices }[] = [
  { label: "Input", field: "input" },
  { label: "Cached input", field: "cached_input" },
  { label: "Cache write", field: "cache_write" },
  { label: "Output", field: "output" },
];

type OnReplace = (price: PriceRecord) => void;

export function PriceTable({ prices, onReplace }: { prices: PriceRecord[]; onReplace: OnReplace }) {
  // `relative` keeps the hidden texts of the cells inside the scroll area.
  return (
    <div className="relative overflow-x-auto rounded-lg border bg-card">
      <table className="w-full text-left text-sm">
        <thead className="border-b text-xs text-muted-foreground">
          <tr>
            <Heading>Model</Heading>
            {COLUMNS.map(({ label }) => (
              <Heading key={label} numeric>
                {label}
              </Heading>
            ))}
            <Heading>In effect</Heading>
            <Heading>Source</Heading>
            <Heading>
              <span className="sr-only">Actions</span>
            </Heading>
          </tr>
        </thead>
        <tbody className="divide-y">
          {prices.map((price) => (
            <PriceRow key={price.id} price={price} onReplace={onReplace} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Heading({ numeric = false, children }: { numeric?: boolean; children: ReactNode }) {
  return (
    <th scope="col" className={`p-3 font-medium whitespace-nowrap ${numeric ? "text-right" : ""}`}>
      {children}
    </th>
  );
}

function PriceRow({ price, onReplace }: { price: PriceRecord; onReplace: OnReplace }) {
  const { provider, model, prices_per_million: base, long_context: long } = price;
  return (
    <tr className="align-top">
      <th scope="row" className="p-3 font-normal">
        <p className="font-medium whitespace-nowrap">{model}</p>
        <p className="text-xs text-muted-foreground">{provider}</p>
        {long && (
          <p className="pt-1 text-xs whitespace-nowrap text-muted-foreground">
            Above {long.above_input_tokens.toLocaleString("en")} input tokens
          </p>
        )}
      </th>
      {COLUMNS.map(({ field }) => (
        <td key={field} className="p-3 text-right font-mono text-xs whitespace-nowrap">
          <p className="leading-5">
            <Amount value={base[field]} />
          </p>
          {long && (
            <p className="pt-5 text-muted-foreground">
              <Amount value={long.prices_per_million[field]} />
            </p>
          )}
        </td>
      ))}
      <td className="p-3 text-xs whitespace-nowrap">
        <p>From {formatDateTime(price.effective_from)}</p>
        {price.effective_to && <p>To {formatDateTime(price.effective_to)}</p>}
      </td>
      <td className="p-3 text-xs text-muted-foreground">
        {price.origin === "admin" ? `Added by an admin: ${price.source}` : price.source}
      </td>
      <td className="p-2">
        {/* Only the last price of a model can be followed by another one. */}
        {price.effective_to === null && (
          <Button
            variant="outline"
            size="sm"
            aria-label={`New price for ${model}`}
            onClick={() => onReplace(price)}
          >
            New price
          </Button>
        )}
      </td>
    </tr>
  );
}

/** An unknown price is never shown as zero. */
function Amount({ value }: { value: string | null }) {
  if (value !== null) return formatPrice(value);
  return (
    <span className="text-muted-foreground">
      <span aria-hidden>—</span>
      <span className="sr-only">Unknown</span>
    </span>
  );
}
