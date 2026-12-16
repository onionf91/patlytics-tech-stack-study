export type TextPart =
  | { kind: "text"; text: string }
  | { kind: "citation"; claim: number; known: boolean };

const CITATION = /\[(\d+)\]/g;

/**
 * Splits model output into plain text and claim citations. The caller renders
 * each part as a React node, so the text is never interpreted as HTML.
 */
export function splitCitations(text: string, knownClaims: ReadonlySet<number>): TextPart[] {
  const parts: TextPart[] = [];
  let cursor = 0;
  for (const match of text.matchAll(CITATION)) {
    if (match.index > cursor) parts.push({ kind: "text", text: text.slice(cursor, match.index) });
    const claim = Number(match[1]);
    parts.push({ kind: "citation", claim, known: knownClaims.has(claim) });
    cursor = match.index + match[0].length;
  }
  if (cursor < text.length) parts.push({ kind: "text", text: text.slice(cursor) });
  return parts;
}
