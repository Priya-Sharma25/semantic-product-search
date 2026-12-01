import { describe, expect, it } from "vitest";
import { highlightParts } from "./highlight.js";

describe("highlightParts", () => {
  it("marks whole words case-insensitively", () => {
    const parts = highlightParts("So Quiet I barely hear it", ["quiet"]);
    expect(parts).toEqual([
      { text: "So ", hit: false },
      { text: "Quiet", hit: true },
      { text: " I barely hear it", hit: false },
    ]);
  });

  it("does not match inside other words", () => {
    expect(highlightParts("unquiet", ["quiet"])).toEqual([{ text: "unquiet", hit: false }]);
  });

  it("prefers the longer phrase", () => {
    const hits = highlightParts("no white cast at all", ["white", "white cast"]).filter((p) => p.hit);
    expect(hits.map((p) => p.text)).toEqual(["white cast"]);
  });

  it("returns the text unchanged with no words", () => {
    expect(highlightParts("hello", [])).toEqual([{ text: "hello", hit: false }]);
  });
});
