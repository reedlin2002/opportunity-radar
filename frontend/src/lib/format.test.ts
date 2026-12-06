import { describe, expect, it } from "vitest";
import { qs } from "./api";
import { engagement, formatPercent, formatScore, metricSummary, timeAgo } from "./format";
import { methodLabel } from "./labels";

describe("formatting", () => {
  it("renders relative time in Traditional Chinese", () => {
    const now = Date.parse("2026-12-06T12:00:00Z");
    expect(timeAgo("2026-12-06T11:55:00Z", now)).toBe("5 分鐘前");
    expect(timeAgo("2026-12-04T12:00:00Z", now)).toBe("前天");
    expect(timeAgo(null, now)).toBe("—");
  });

  it("never shows a missing score as zero", () => {
    expect(formatScore(null)).toBe("—");
    expect(formatScore(59.6)).toBe("60");
    expect(formatPercent(0.755)).toBe("76%");
  });

  it("summarises engagement metrics", () => {
    expect(engagement({ points: 10, comments: 5, stars: 2 })).toBe(17);
    expect(metricSummary({ points: 0, comments: 3, stars: 1200 }).map((m) => m.label)).toEqual(["留言", "星"]);
  });

  it("labels classification methods honestly", () => {
    expect(methodLabel("rules")).toBe("規則");
    expect(methodLabel("llm:ollama:qwen3:4b")).toBe("AI（ollama:qwen3:4b）");
    expect(methodLabel(null)).toBe("未分類");
  });

  it("builds query strings without empty values", () => {
    expect(qs({ q: "ocr", type: "", page: 2, bookmarked: false, dups: true })).toBe("?q=ocr&page=2&dups=true");
    expect(qs({})).toBe("");
  });
});
