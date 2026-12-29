import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import { Button } from "./button";

it("renders a button and lets the caller override its classes", () => {
  render(<Button className="px-8">Save</Button>);

  const button = screen.getByRole("button", { name: "Save" });
  expect(button).toHaveClass("bg-primary", "px-8");
  expect(button).not.toHaveClass("px-4");
});

it("styles its child when asChild is set", () => {
  render(
    <Button asChild variant="outline">
      <a href="/docs">Docs</a>
    </Button>,
  );

  expect(screen.getByRole("link", { name: "Docs" })).toHaveClass("border");
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});
