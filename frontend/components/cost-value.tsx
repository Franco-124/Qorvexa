import type { Cost } from "@/lib/analytics";
import { formatCount, formatMoney } from "@/lib/format";

/** A cost with what is known about it: `≈` when a part is estimated, `≥` when a part is missing. */
export function CostValue({ cost }: { cost: Cost }) {
  if (cost.amount === null) return <span className="text-muted-foreground">unavailable</span>;
  const sign = cost.complete ? (cost.estimated_count > 0 ? "≈ " : "") : "≥ ";
  return (
    <span title={costNotes(cost).join(". ") || undefined}>
      {sign}
      {formatMoney(cost.amount)}
    </span>
  );
}

export function costNotes({ unavailable_count, estimated_count }: Cost): string[] {
  return [
    ...(unavailable_count > 0 ? [`${calls(unavailable_count)} without a known cost`] : []),
    ...(estimated_count > 0 ? [`${calls(estimated_count)} with an estimated cost`] : []),
  ];
}

const calls = (count: number) => `${formatCount(count)} ${count === 1 ? "call" : "calls"}`;
