import type { Metadata } from "next";

import { PricingPanel } from "./pricing-panel";

export const metadata: Metadata = { title: "Pricing" };

export default function PricingPage() {
  return <PricingPanel />;
}
