"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EmptyNotice, ErrorNotice, LoadingNotice } from "@/components/ui/notice";
import { usePrices, type PriceRecord } from "@/lib/pricing";

import { AddPriceForm } from "./add-price-form";
import { PriceTable } from "./price-table";

function matches({ provider, model, aliases }: PriceRecord, search: string): boolean {
  const text = search.trim().toLowerCase();
  return [provider, model, ...aliases].some((value) => value.toLowerCase().includes(text));
}

export function PricingPanel() {
  // `base` is the price that the form starts from: the model gets a new one, or none is given.
  const [form, setForm] = useState<{ base?: PriceRecord }>();
  const [search, setSearch] = useState("");
  const [history, setHistory] = useState(false);
  const { data, isPending, error, refetch } = usePrices(history);

  const prices = (data ?? []).filter((price) => matches(price, search));
  return (
    <div className="space-y-6">
      <div className="max-w-2xl space-y-1">
        <h1 className="text-xl font-semibold">Pricing</h1>
        <p className="text-sm text-muted-foreground">
          US dollars per million tokens, for every project. Prices are never edited: a new one
          closes the previous one, and the cost of the calls already received does not change.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-4">
        <Input
          type="search"
          aria-label="Search models"
          placeholder="Provider or model"
          className="max-w-xs"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={history}
            onChange={(event) => setHistory(event.target.checked)}
          />
          Show past and future prices
        </label>
        <Button size="sm" onClick={() => setForm({})}>
          Add a model
        </Button>
      </div>
      {form && (
        <AddPriceForm
          key={form.base?.id ?? "new"}
          base={form.base}
          onClose={() => setForm(undefined)}
        />
      )}
      {isPending ? (
        <LoadingNotice />
      ) : error ? (
        <ErrorNotice error={error} onRetry={() => void refetch()} />
      ) : prices.length === 0 ? (
        <EmptyNotice title={search ? "No model matches the search" : "No prices yet"}>
          The cost of a call to a model without a price is unavailable.
        </EmptyNotice>
      ) : (
        <PriceTable prices={prices} onReplace={(base) => setForm({ base })} />
      )}
    </div>
  );
}
