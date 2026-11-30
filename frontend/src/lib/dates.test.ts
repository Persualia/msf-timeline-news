import { describe, expect, it } from "vitest";

import { formatLongDate, parseIsoDate, shiftIsoDate, toIsoDate, todayInMadrid } from "./dates";

describe("parseIsoDate", () => {
  it("parses a calendar date as local midnight", () => {
    const date = parseIsoDate("2026-11-20");

    expect(date && [date.getFullYear(), date.getMonth(), date.getDate(), date.getHours()]).toEqual([
      2026, 10, 20, 0,
    ]);
  });

  it.each(["", "20-11-2026", "2026-02-30", "2026-13-01", "2026-11-20T10:00", null, undefined])(
    "rejects %s",
    (value) => {
      expect(parseIsoDate(value)).toBeNull();
    },
  );
});

describe("toIsoDate", () => {
  it("round-trips with parseIsoDate", () => {
    expect(toIsoDate(parseIsoDate("2024-02-29") as Date)).toBe("2024-02-29");
  });
});

describe("shiftIsoDate", () => {
  it.each([
    ["2026-11-20", 1, "2026-11-21"],
    ["2026-01-01", -1, "2025-12-31"],
    ["2024-02-28", 1, "2024-02-29"],
    ["2026-02-28", 1, "2026-03-01"],
  ])("%s %+d day -> %s", (value, days, expected) => {
    expect(shiftIsoDate(value, days)).toBe(expected);
  });
});

describe("todayInMadrid", () => {
  it("uses the calendar of Madrid, not UTC", () => {
    expect(todayInMadrid(new Date("2026-11-19T23:30:00Z"))).toBe("2026-11-20");
    expect(todayInMadrid(new Date("2026-11-20T12:00:00Z"))).toBe("2026-11-20");
  });
});

describe("formatLongDate", () => {
  it("formats in Spanish", () => {
    expect(formatLongDate("2026-11-20")).toBe("20 de noviembre de 2026");
  });
});
