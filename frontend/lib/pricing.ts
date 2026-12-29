import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";

/** Decimal strings per million tokens. `null` means that the price is not known. */
export type Prices = {
  input: string;
  cached_input: string | null;
  cache_write: string | null;
  output: string;
};

/** API_CONTRACTS §9. */
export type PriceRecord = {
  id: string;
  provider: string;
  model: string;
  aliases: string[];
  prices_per_million: Prices;
  long_context: { above_input_tokens: number; prices_per_million: Prices } | null;
  currency: string;
  effective_from: string;
  effective_to: string | null;
  source: string;
  origin: "catalog" | "admin";
};

const PRICING = ["pricing"];

/** The prices in effect now, or every record when `history` is on. */
export function usePrices(history: boolean) {
  return useQuery({
    queryKey: [...PRICING, { history }],
    queryFn: ({ signal }) =>
      api<{ data: PriceRecord[] }>(`/pricing?include_history=${history}`, { signal }),
    select: ({ data }) => data,
  });
}

export type NewPrice = Pick<
  PriceRecord,
  "provider" | "model" | "aliases" | "prices_per_million" | "long_context" | "effective_from" | "source"
>;

export function useAddPrice() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: NewPrice) => api<PriceRecord>("/pricing", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: PRICING }),
  });
}
