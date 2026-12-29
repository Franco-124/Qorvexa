import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError } from "@/lib/api";

import { LoginForm } from "./login-form";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));
vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

beforeEach(() => {
  vi.mocked(api).mockReset();
  replace.mockReset();
});

function logIn() {
  render(<LoginForm next="/traces" />);
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "admin@example.com" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "a long password" } });
  fireEvent.click(screen.getByRole("button", { name: "Log in" }));
}

describe("LoginForm", () => {
  it("opens the requested page after login", async () => {
    vi.mocked(api).mockResolvedValue(undefined);
    logIn();

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/traces"));
    expect(api).toHaveBeenCalledWith("/auth/login", {
      method: "POST",
      body: { email: "admin@example.com", password: "a long password" },
      redirectToLogin: false,
    });
  });

  it("shows why the login failed and allows another attempt", async () => {
    vi.mocked(api).mockRejectedValue(new ApiError(429, "rate_limited", "Too many attempts."));
    logIn();

    expect(await screen.findByRole("alert")).toHaveTextContent("Too many attempts.");
    expect(screen.getByRole("button", { name: "Log in" })).toBeEnabled();
    expect(replace).not.toHaveBeenCalled();
  });

  it("cannot be sent twice", () => {
    vi.mocked(api).mockReturnValue(new Promise(() => {}));
    logIn();

    expect(screen.getByRole("button", { name: "Logging in…" })).toBeDisabled();
  });
});
