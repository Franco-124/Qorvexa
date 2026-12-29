"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";

export function LogoutButton() {
  const [error, setError] = useState<string>();
  const [pending, setPending] = useState(false);

  async function logOut() {
    setError(undefined);
    setPending(true);
    try {
      await api("/auth/logout", { method: "POST" });
      // A full load on purpose: no data of the session stays in memory.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/login");
    } catch (cause) {
      setError(errorMessage(cause));
      setPending(false);
    }
  }

  return (
    <div className="max-md:ml-auto">
      {error && (
        <p role="alert" className="px-2 pb-1 text-xs text-destructive">
          {error}
        </p>
      )}
      <Button
        variant="ghost"
        size="sm"
        className="px-2 text-muted-foreground md:w-full md:justify-start"
        onClick={logOut}
        disabled={pending}
      >
        Log out
      </Button>
    </div>
  );
}
