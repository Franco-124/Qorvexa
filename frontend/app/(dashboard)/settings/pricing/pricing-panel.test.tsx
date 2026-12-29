import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { QueryProvider } from "@/components/query-provider";
import { api } from "@/lib/api";
import type { PriceRecord } from "@/lib/pricing";

import { PricingPanel } from "./pricing-panel";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

const price = (changes: Partial<PriceRecord>): PriceRecord => ({
  id: "1",
  provider: "openai",
  model: "example-mini",
  aliases: ["example-mini-dated"],
  prices_per_million: {
    input: "0.400000000",
    cached_input: "0.000000000",
    cache_write: null,
    output: "1.600000000",
  },
  long_context: null,
  currency: "USD",
  effective_from: "2026-12-15T12:00:00.000000Z",
  effective_to: null,
  source: "bundled catalog 2026.12.1",
  origin: "catalog",
  ...changes,
});

const other = price({
  id: "2",
  provider: "anthropic",
  model: "example-large",
  aliases: [],
  long_context: {
    above_input_tokens: 200000,
    prices_per_million: { ...price({}).prices_per_million, input: "6.000000000" },
  },
});
const past = price({ id: "3", effective_to: "2026-12-16T12:00:00.000000Z", origin: "admin" });

beforeEach(() => {
  vi.mocked(api).mockImplementation(async (path) => ({
    data: path.endsWith("true") ? [price({}), other, past] : [price({}), other],
  }));
});

function show() {
  render(
    <QueryProvider>
      <PricingPanel />
    </QueryProvider>,
  );
}

const row = (name: RegExp) => screen.findByRole("row", { name });

describe("pricing", () => {
  it("tells an unknown price from a free one", async () => {
    show();
    const cells = within(await row(/example-mini/)).getAllByRole("cell");

    expect(cells.slice(0, 4).map((cell) => cell.textContent)).toEqual([
      "$0.40",
      "$0.00",
      "—Unknown",
      "$1.60",
    ]);
  });

  it("shows the prices of long calls", async () => {
    show();
    const large = await row(/example-large/);

    expect(large).toHaveTextContent("Above 200,000 input tokens");
    expect(large).toHaveTextContent("$6.00");
  });

  it("finds a model by its alias", async () => {
    show();
    await row(/example-large/);
    const search = screen.getByLabelText("Search models");
    fireEvent.change(search, { target: { value: "MINI-dated" } });
    expect(screen.getAllByRole("row")).toHaveLength(2);

    fireEvent.change(search, { target: { value: "nothing" } });
    expect(screen.getByText("No model matches the search")).toBeVisible();
  });

  it("adds the closed prices when asked", async () => {
    show();
    await row(/example-large/);
    fireEvent.click(screen.getByLabelText("Show past and future prices"));

    expect(await screen.findByText(/^To /)).toBeVisible();
    expect(screen.getByText(/^Added by an admin/)).toBeVisible();
    expect(screen.getAllByRole("row")).toHaveLength(4);
  });
});
