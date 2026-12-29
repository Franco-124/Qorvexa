import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { resetNavigation } from "@/test/navigation";

vi.mock("next/navigation", () => import("@/test/navigation"));

afterEach(() => {
  cleanup();
  resetNavigation();
});
