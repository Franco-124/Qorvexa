"use client";

import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";

type ConfirmButtonProps = {
  label: string;
  /** Names the target when several buttons share a label. */
  accessibleLabel?: string;
  question: ReactNode;
  pending: boolean;
  onConfirm: () => void;
};

/** A destructive action that asks before it runs. */
export function ConfirmButton(props: ConfirmButtonProps) {
  const { label, accessibleLabel, question, pending, onConfirm } = props;
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <Button
        variant="outline"
        size="sm"
        aria-label={accessibleLabel}
        onClick={() => setAsking(true)}
      >
        {label}
      </Button>
    );
  }
  return (
    <div role="group" aria-label="Confirm" className="flex flex-wrap items-center gap-2 text-sm">
      <span>{question}</span>
      <Button variant="destructive" size="sm" autoFocus disabled={pending} onClick={onConfirm}>
        Yes, {label.toLowerCase()}
      </Button>
      <Button variant="ghost" size="sm" disabled={pending} onClick={() => setAsking(false)}>
        Cancel
      </Button>
    </div>
  );
}
