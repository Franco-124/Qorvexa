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
