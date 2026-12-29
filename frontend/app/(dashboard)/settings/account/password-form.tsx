"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { api, errorMessage, fieldErrors } from "@/lib/api";

type Result = { message?: string; done?: boolean; fields?: Record<string, string> };

export function PasswordForm() {
  const [result, setResult] = useState<Result>({});
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const element = event.currentTarget;
    const form = new FormData(element);
    if (form.get("new_password") !== form.get("confirmation")) {
      setResult({ fields: { confirmation: "The passwords do not match." } });
      return;
    }
    setResult({});
    setPending(true);
    try {
      await api("/auth/password", {
        method: "POST",
        body: {
          current_password: form.get("current_password"),
          new_password: form.get("new_password"),
        },
      });
      element.reset();
      setResult({ message: "Password changed.", done: true });
    } catch (cause) {
      setResult({ message: errorMessage(cause), fields: fieldErrors(cause) });
    } finally {
      setPending(false);
    }
  }

  const fields = result.fields ?? {};
  return (
    <form method="post" onSubmit={submit} className="space-y-4">
      <Field
        label="Current password"
        name="current_password"
        type="password"
        autoComplete="current-password"
        required
        error={fields.current_password}
      />
      <Field
        label="New password"
        name="new_password"
        type="password"
        autoComplete="new-password"
        required
        minLength={12}
        maxLength={128}
        hint="12 to 128 characters."
        error={fields.new_password}
      />
      <Field
        label="Repeat the new password"
        name="confirmation"
        type="password"
        autoComplete="new-password"
        required
        error={fields.confirmation}
      />
      {result.message && (
        <p
          role={result.done ? "status" : "alert"}
          className={result.done ? "text-sm text-success" : "text-sm text-destructive"}
        >
          {result.message}
        </p>
      )}
      <Button type="submit" disabled={pending}>
        {pending ? "Changing…" : "Change password"}
      </Button>
    </form>
  );
}
