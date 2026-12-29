import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError } from "@/lib/api";

import { PasswordForm } from "./password-form";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

beforeEach(() => void vi.mocked(api).mockReset());

function change(confirmation = "a new long password") {
  render(<PasswordForm />);
  const fill = (label: string, value: string) =>
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fill("Current password", "the old password");
  fill("New password", "a new long password");
  fill("Repeat the new password", confirmation);
  fireEvent.click(screen.getByRole("button", { name: "Change password" }));
}

describe("PasswordForm", () => {
  it("changes the password and clears the form", async () => {
    vi.mocked(api).mockResolvedValue(undefined);
    change();

    expect(await screen.findByRole("status")).toHaveTextContent("Password changed.");
    expect(screen.getByLabelText("New password")).toHaveValue("");
    expect(api).toHaveBeenCalledWith("/auth/password", {
      method: "POST",
      body: { current_password: "the old password", new_password: "a new long password" },
    });
  });

  it("does not send passwords that do not match", () => {
    change("another password");

    expect(screen.getByLabelText("Repeat the new password")).toHaveAccessibleDescription(
      "The passwords do not match.",
    );
    expect(api).not.toHaveBeenCalled();
  });

  it("shows the error next to the field it belongs to", async () => {
    const details = [{ field: "current_password", issue: "is not correct" }];
    vi.mocked(api).mockRejectedValue(
      new ApiError(422, "validation_error", "Check the fields.", details),
    );
    change();

    expect(await screen.findByRole("alert")).toHaveTextContent("Check the fields.");
    expect(screen.getByLabelText("Current password")).toHaveAccessibleDescription("is not correct");
    expect(screen.getByLabelText("Current password")).toBeInvalid();
  });
});
