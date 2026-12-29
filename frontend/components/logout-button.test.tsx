import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { api, ApiError } from "@/lib/api";

import { LogoutButton } from "./logout-button";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

const assign = vi.fn();
afterEach(() => {
  vi.restoreAllMocks();
  assign.mockReset();
});

function logOut() {
  vi.spyOn(window, "location", "get").mockReturnValue({ assign } as unknown as Location);
  render(<LogoutButton />);
  fireEvent.click(screen.getByRole("button", { name: "Log out" }));
}

describe("LogoutButton", () => {
  it("closes the session and loads the login", async () => {
    vi.mocked(api).mockResolvedValue(undefined);
    logOut();

    await waitFor(() => expect(assign).toHaveBeenCalledWith("/login"));
    expect(api).toHaveBeenCalledWith("/auth/logout", { method: "POST" });
  });

  it("says so when the session could not be closed", async () => {
    vi.mocked(api).mockRejectedValue(new ApiError(503, "unavailable", "Try again later."));
    logOut();

    expect(await screen.findByRole("alert")).toHaveTextContent("Try again later.");
    expect(assign).not.toHaveBeenCalled();
  });
});
