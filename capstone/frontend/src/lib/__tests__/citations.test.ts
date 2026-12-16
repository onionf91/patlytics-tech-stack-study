import { describe, expect, it } from "vitest";
import { splitCitations } from "../citations";

const known = new Set([1, 2, 3]);

describe("splitCitations", () => {
  it("splits text and citations in order", () => {
    expect(splitCitations("Reads on [1] and [2].", known)).toEqual([
      { kind: "text", text: "Reads on " },
      { kind: "citation", claim: 1, known: true },
      { kind: "text", text: " and " },
      { kind: "citation", claim: 2, known: true },
      { kind: "text", text: "." },
    ]);
  });

  it("marks a citation of a claim that does not exist", () => {
    expect(splitCitations("[9]", known)).toEqual([{ kind: "citation", claim: 9, known: false }]);
  });

  it("keeps markup in model output as plain text", () => {
    const text = '<img src=x onerror="alert(1)"> [1]';
    expect(splitCitations(text, known)[0]).toEqual({
      kind: "text",
      text: '<img src=x onerror="alert(1)"> ',
    });
  });

  it("returns one text part when there is nothing to cite", () => {
    expect(splitCitations("No overlap.", known)).toEqual([{ kind: "text", text: "No overlap." }]);
    expect(splitCitations("", known)).toEqual([]);
  });
});
