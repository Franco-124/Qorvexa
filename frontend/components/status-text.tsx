import { cn } from "@/lib/utils";

const COLORS: Record<string, string | undefined> = {
  success: "bg-success",
  error: "bg-destructive",
  incomplete: "bg-warning",
};

/** The status of a trace or a span: a mark of its color beside the word. */
export function StatusText({ status }: { status: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span aria-hidden className={cn("size-2 rounded-full", COLORS[status] ?? "bg-muted")} />
      {status}
    </span>
  );
}
