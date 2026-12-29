import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { QueryProvider } from "@/components/query-provider";
import { api, ApiError } from "@/lib/api";
import type { PriceRecord } from "@/lib/pricing";

import { AddPriceForm } from "./add-price-form";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

const prices = { input: "0.100000000", cached_input: null, cache_write: null, output: "10.000000000" };
const base: PriceRecord = {
  id: "1",
  provider: "openai",
  model: "example-mini",
  aliases: ["example-mini-dated", "mini"],
  prices_per_million: prices,
  long_context: { above_input_tokens: 100000, prices_per_million: prices },
  currency: "USD",
  effective_from: "2026-12-15T12:00:00.000000Z",
  effective_to: null,
  source: "bundled catalog 2026.12.1",
  origin: "catalog",
};
const onClose = vi.fn();

beforeEach(() => {
  vi.mocked(api).mockReset();
  onClose.mockReset();
});

function show(from?: PriceRecord) {
  render(
    <QueryProvider>
      <AddPriceForm base={from} onClose={onClose} />
    </QueryProvider>,
  );
}

const type = (label: string, value: string) =>
  fireEvent.change(screen.getAllByLabelText(label)[0], { target: { value } });
const submit = () => fireEvent.click(screen.getByRole("button", { name: "Add price" }));

describe("AddPriceForm", () => {
  it("adds a model, and sends the missing prices as unknown", async () => {
    vi.mocked(api).mockResolvedValue({ ...base, model: "my-model" });
    show();
    type("Provider", "local");
    type("Model", "my-model");
    type("Input", "0.25");
    type("Output", "0");
    type("In effect from", "2026-12-20T10:30");
    type("Source", "internal rate");
    submit();

    expect(await screen.findByRole("status")).toHaveTextContent("my-model has a new price from");
    expect(api).toHaveBeenCalledWith("/pricing", {
      method: "POST",
      body: {
        provider: "local",
        model: "my-model",
        aliases: [],
        prices_per_million: { input: "0.25", output: "0", cached_input: null, cache_write: null },
        long_context: null,
        effective_from: new Date(2026, 11, 20, 10, 30).toISOString(),
        source: "internal rate",
      },
    });
  });

  it("starts from the current price and keeps its names and long-call prices", async () => {
    vi.mocked(api).mockResolvedValue(base);
    show(base);
    type("Input", "0.2");
    type("Source", "new rate");
    submit();
    await screen.findByRole("status");

    const unknown = { cached_input: null, cache_write: null };
    expect(vi.mocked(api).mock.calls[0][1]?.body).toMatchObject({
      provider: "openai",
      model: "example-mini",
      aliases: ["example-mini-dated", "mini"],
      prices_per_million: { input: "0.2", output: "10", ...unknown },
      long_context: {
        above_input_tokens: 100000,
        prices_per_million: { input: "0.1", output: "10", ...unknown },
      },
    });
  });

  it("shows the errors next to their price", async () => {
    const details = [{ field: "prices_per_million.input", issue: "is too large" }];
    vi.mocked(api).mockRejectedValue(new ApiError(422, "validation_error", "Not valid.", details));
    show(base);
    type("Source", "new rate");
    submit();

    expect(await screen.findByRole("alert")).toHaveTextContent("Not valid.");
    expect(screen.getAllByLabelText("Input")[0]).toHaveAccessibleDescription(/is too large/);
  });

  it("closes without sending anything", () => {
    show(base);
    const cancel = screen.getByRole("button", { name: "Cancel" });
    expect(cancel).toHaveAttribute("type", "button");
    fireEvent.click(cancel);

    expect(onClose).toHaveBeenCalled();
    expect(api).not.toHaveBeenCalled();
  });
});
