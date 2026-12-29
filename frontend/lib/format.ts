const DATE_TIME = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" });

/** A contract timestamp in the time zone of the browser. */
export function formatDateTime(timestamp: string): string {
  return DATE_TIME.format(new Date(timestamp));
}
