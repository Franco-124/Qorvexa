import { describe, expect, it } from "vitest";

import { filtersOf, parseMetadata, toApiQuery, toCacheKey, withParam } from "./filters";

const NOW = Date.UTC(2026, 11, 15, 12);
const search = (text: string) => new URLSearchParams(text);

describe("filters", () => {
  it("asks for the last 24 hours by default", () => {
    expect(Object.fromEntries(search(toApiQuery(search(""), "p1", NOW)))).toEqual({
      project_id: "p1",
      from: "2026-12-14T12:00:00.000Z",
      to: "2026-12-15T12:00:00.000Z",
    });
  });

  it("sends the filters and nothing else of the address", () => {
    const query = search(
      toApiQuery(search("range=1h&agent=a%20b&metadata.tier=gold&project_id=x&sort=-cost"), "p1", NOW),
    );

    expect(query.get("from")).toBe("2026-12-15T11:00:00.000Z");
    expect(query.get("project_id")).toBe("p1");
    expect(query.get("agent")).toBe("a b");
    expect(query.get("metadata.tier")).toBe("gold");
    expect(query.has("range") || query.has("sort")).toBe(false);
  });

  it("ignores a range that does not exist", () => {
    expect(toCacheKey(search("range=5y"))).toBe(toCacheKey(search("")));
  });

  it("has the same data for the same filters in another order", () => {
    expect(toCacheKey(search("agent=a&model=m"))).toBe(toCacheKey(search("model=m&agent=a")));
    expect(toCacheKey(search("agent=a"))).not.toBe(toCacheKey(search("agent=b")));
  });

  it("names the filters", () => {
    expect(filtersOf(search("status=error&metadata.tier=gold&other=1"))).toEqual([
      { name: "status", label: "Status", value: "error" },
      { name: "metadata.tier", label: "tier", value: "gold" },
    ]);
  });

  it("changes one parameter and keeps the others", () => {
    expect(withParam(search("range=7d&agent=a"), "agent", null)).toBe("?range=7d");
    expect(withParam(search("range=7d"), "agent", "a&b")).toBe("?range=7d&agent=a%26b");
  });

  it.each([
    ["tier=gold", { name: "metadata.tier", value: "gold" }],
    ["a = b=c", { name: "metadata.a", value: "b=c" }],
    ["tier", null],
    ["=gold", null],
    ["tier=", null],
  ])("reads the metadata %s", (text, expected) => {
    expect(parseMetadata(text)).toEqual(expected);
  });
});
