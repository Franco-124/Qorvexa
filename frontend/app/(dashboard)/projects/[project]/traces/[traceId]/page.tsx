import type { Metadata } from "next";

import { TracePanel } from "./trace-panel";

export const metadata: Metadata = { title: "Trace" };

export default async function TracePage({ params }: PageProps<"/projects/[project]/traces/[traceId]">) {
  return <TracePanel traceId={(await params).traceId} />;
}
