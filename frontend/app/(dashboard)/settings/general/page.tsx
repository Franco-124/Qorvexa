import type { Metadata } from "next";

import { GeneralPanel } from "./general-panel";

export const metadata: Metadata = { title: "Project settings" };

export default function GeneralPage() {
  return <GeneralPanel />;
}
