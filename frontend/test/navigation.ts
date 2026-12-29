import { vi } from "vitest";

/** Stands in for `next/navigation` in every test (see `vitest.setup.ts`). */
const initial = { pathname: "/", params: {} as Record<string, string>, search: "" };

export const location = { ...initial };
export const router = { push: vi.fn(), replace: vi.fn() };

export function resetNavigation(): void {
  Object.assign(location, initial);
  router.push.mockReset();
  router.replace.mockReset();
}

export const useRouter = () => router;
export const usePathname = () => location.pathname;
export const useParams = () => location.params;
export const useSearchParams = () => new URLSearchParams(location.search);
