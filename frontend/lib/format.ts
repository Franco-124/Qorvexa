const DATE_TIME = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" });

/** A contract timestamp in the time zone of the browser. */
export function formatDateTime(timestamp: string): string {
  return DATE_TIME.format(new Date(timestamp));
}

/**
 * A decimal string in US dollars, with at least two decimals and no zeros after them. It works on
 * the text, because a JavaScript number cannot hold every price exactly.
 */
export function formatPrice(amount: string): string {
  const [whole, decimals = ""] = amount.split(".");
  return `$${whole}.${decimals.replace(/0+$/, "").padEnd(2, "0")}`;
}

/** The same decimal without the zeros at its end, as a person would type it. */
export function trimDecimal(amount: string): string {
  return amount.includes(".") ? amount.replace(/\.?0+$/, "") : amount;
}

const COUNT = new Intl.NumberFormat("en");
const COMPACT = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
const PERCENT = new Intl.NumberFormat("en", { style: "percent", maximumFractionDigits: 1 });
const DOLLARS = new Intl.NumberFormat("en", { style: "currency", currency: "USD" });
const THREE_DIGITS = new Intl.NumberFormat("en", { maximumSignificantDigits: 3 });

/** What the dashboard shows for a value that nobody reported. Unknown is not zero. */
export const UNKNOWN = "—";

/** An amount to read at a glance. Small ones keep three digits, so they never look like zero. */
export function formatMoney(amount: string | null): string {
  if (amount === null) return UNKNOWN;
  // Intl rounds the text itself. As a JavaScript number, 0.002865 is a little less and rounds down.
  const exact = amount as Intl.StringNumericLiteral;
  const value = Number(amount);
  return value === 0 || value >= 1 ? DOLLARS.format(exact) : formatPrice(THREE_DIGITS.format(exact));
}

export function formatCount(value: number | null): string {
  if (value === null) return UNKNOWN;
  return value < 10_000 ? COUNT.format(value) : COMPACT.format(value);
}

export function formatPercent(share: number | null): string {
  return share === null ? UNKNOWN : PERCENT.format(share);
}

export function formatDuration(milliseconds: number | null): string {
  if (milliseconds === null) return UNKNOWN;
  if (milliseconds < 999.5) return `${COUNT.format(Number(milliseconds.toPrecision(3)))} ms`;
  const seconds = milliseconds / 1000;
  if (seconds < 59.95) return `${Number(seconds.toPrecision(3))} s`;
  const whole = Math.round(seconds);
  const minutes = Math.floor(whole / 60);
  if (minutes < 60) return `${minutes}m ${whole % 60}s`;
  return `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
}
