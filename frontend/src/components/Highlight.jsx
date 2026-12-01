import { highlightParts } from "../lib/highlight.js";

export default function Highlight({ text, words }) {
  return (
    <>
      {highlightParts(text, words).map((p, i) =>
        p.hit ? <mark key={i} className="hl text-inherit">{p.text}</mark> : <span key={i}>{p.text}</span>,
      )}
    </>
  );
}
