import type { ReactNode } from "react";

import { NavLinks } from "@/components/nav-links";

const SECTIONS = [
  { label: "Projects", href: "/settings/projects" },
  { label: "General", href: "/settings/general" },
  { label: "API keys", href: "/settings/api-keys" },
  { label: "Pricing", href: "/settings/pricing" },
  { label: "Account", href: "/settings/account" },
];

export default function SettingsLayout({ children }: { children: ReactNode }) {
  return (
    <div className="space-y-6">
      <NavLinks label="Settings" links={SECTIONS} className="border-b pb-3" />
      {children}
    </div>
  );
}
