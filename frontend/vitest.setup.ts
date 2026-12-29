import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { resetNavigation } from "@/test/navigation";

vi.mock("next/navigation", () => import("@/test/navigation"));

// jsdom has no layout, so it has no ResizeObserver. The charts only need it to exist.
vi.stubGlobal(
  "ResizeObserver",
  class {
    observe() {}
    unobserve() {}
    disconnect() {}
  },
);

afterEach(() => {
  cleanup();
  resetNavigation();
});
