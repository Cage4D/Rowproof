import type { Schema } from "../client";
import "./revision.css";

// Align complete tokens, preserving the actual text and leaving repeated words in order.
// For unusually long claims, show both strings without allocating a quadratic table.
function align(before: string, after: string) {
  const tokens = (s: string) => s.match(/[\p{L}\p{M}\p{N}]+(?:[.,]\p{N}+)*%?|[^\s]/gu) ?? [];
  const a = tokens(before),
    b = tokens(after);
  if (a.length * b.length > 120000) return [before, after];
  const lengths = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      lengths[i][j] =
        a[i] === b[j] ? 1 + lengths[i + 1][j + 1] : Math.max(lengths[i + 1][j], lengths[i][j + 1]);
  const keepA = new Set<number>(),
    keepB = new Set<number>();
  let i = 0,
    j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      keepA.add(i++);
      keepB.add(j++);
    } else if (lengths[i + 1][j] >= lengths[i][j + 1]) i++;
    else j++;
  }
  function paint(text: string, words: string[], keep: Set<number>, added: boolean) {
    let pos = 0;
    const parts = [];
    for (let i = 0; i < words.length; ) {
      const start = text.indexOf(words[i], pos);
      const unchanged = keep.has(i);
      parts.push(text.slice(pos, start));
      do {
        pos = text.indexOf(words[i], pos) + words[i].length;
        i++;
      } while (i < words.length && keep.has(i) === unchanged);
      const value = text.slice(start, pos);
      parts.push(unchanged ? value : added ? <ins key={i}>{value}</ins> : <del key={i}>{value}</del>);
    }
    parts.push(text.slice(pos));
    return parts;
  }
  return [paint(before, a, keepA, false), paint(after, b, keepB, true)];
}

const edits: Record<string, string> = {
  state_direction: "States which group leads.",
  reverse_direction: "Reverses the comparison to match the counts.",
  remove_magnitude: "Removes a size the figures do not support.",
  replace_magnitude: "Corrects the size of the difference.",
  narrow_scope: "Limits the comparison to the overall result.",
  weaken_to_possible: "Shows what can happen under some mixes.",
  state_impossible: "Rules out the proposed result for the allowed mixes.",
};

export function Revision({
  original,
  option,
  checked,
}: {
  original: string;
  option: Schema["CandidateOut"];
  checked?: string | null;
}) {
  const [before, after] = align(original, checked || option.text);
  return (
    <>
      <div className="copy-compare">
        <div>
          <b>Original comparison</b>
          <p>{before}</p>
        </div>
        <div>
          <b>{checked ? "Checked revision" : "Proposed revision"}</b>
          <p>{after}</p>
        </div>
      </div>
      <p className="edit-note">
        {edits[option.edit]}{" "}
        {option.adds_qualification
          ? "Adds the category results that the total alone leaves out."
          : option.edit === "as_written"
            ? "The original comparison holds. The revision makes its scope explicit."
            : ""}
      </p>
      {option.changed_fields.length > 0 && (
        <details>
          <summary>Comparison details</summary>
          {option.changed_fields.map((c) => (
            <p key={c.field}>
              {c.field.replaceAll("_", " ")} · {JSON.stringify(c.from) ?? "none"} → {JSON.stringify(c.to)}
            </p>
          ))}
        </details>
      )}
    </>
  );
}
