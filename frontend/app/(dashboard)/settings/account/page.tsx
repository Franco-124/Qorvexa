import type { Metadata } from "next";

import { PasswordForm } from "./password-form";

export const metadata: Metadata = { title: "Account" };

export default function AccountPage() {
  return (
    <div className="max-w-md space-y-6">
      <div className="space-y-1">
        <h1 className="text-xl font-semibold">Change password</h1>
        <p className="text-sm text-muted-foreground">
          Every other session is closed. This one stays open.
        </p>
      </div>
      <PasswordForm />
    </div>
  );
}
