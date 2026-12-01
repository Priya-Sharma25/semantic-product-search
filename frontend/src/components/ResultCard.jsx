import { Link } from "react-router-dom";
import Highlight from "./Highlight.jsx";
import SaveButton from "./SaveButton.jsx";

const CAT_COLOR = { All_Beauty: "text-beauty", Appliances: "text-appliances", Video_Games: "text-games" };

export function Stars({ value }) {
  if (value == null) return null;
  const full = Math.round(value);
  return (
    <span className="text-star" aria-label={`${value.toFixed(1)} out of 5 stars`}>
      {"★".repeat(full)}<span className="text-line">{"★".repeat(5 - full)}</span>
    </span>
  );
}

export function Thumb({ src, className = "" }) {
  return src ? (
    <img src={src} alt="" loading="lazy" className={`rounded-lg border border-line bg-white object-contain ${className}`} />
  ) : (
    <div className={`rounded-lg border border-line bg-sunk ${className}`} aria-hidden="true" />
  );
}

export default function ResultCard({ r, query, model }) {
  const cosine = model !== "bm25";
  const pct = cosine ? Math.max(0, Math.min(1, r.score)) * 100 : null;
  return (
    <article className="grid grid-cols-[2rem_4.5rem_minmax(0,1fr)] gap-3 border-b border-line py-4 last:border-0">
      <span className="pt-1 font-mono text-xs text-muted">{String(r.rank).padStart(2, "0")}</span>
      <Thumb src={r.image_url} className="h-[4.5rem] w-[4.5rem]" />
      <div className="min-w-0">
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
          <Link to={`/product/${r.asin}?q=${encodeURIComponent(query)}`} className="font-semibold text-heading hover:text-primary hover:underline">
            {r.title}
          </Link>
          <span className="flex items-center gap-2 font-mono text-xs" title={cosine ? "Cosine similarity" : "BM25 score"}>
            {pct != null && (
              <span className="h-1.5 w-14 overflow-hidden rounded bg-sunk"><span className="block h-full bg-primary" style={{ width: `${pct}%` }} /></span>
            )}
            {r.score.toFixed(cosine ? 2 : 1)}
          </span>
        </div>
        <div className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-muted">
          <Stars value={r.rating} />
          {r.rating != null && <span>{r.rating.toFixed(1)} · {r.rating_count.toLocaleString()} ratings</span>}
          {r.price != null && <span>${r.price.toFixed(2)}</span>}
          <span className={CAT_COLOR[r.category]}>{r.category_label}</span>
        </div>
        {r.snippet && (
          <p className="mt-2 border-l-2 border-line pl-3 text-sm italic">
            “<Highlight text={r.snippet} words={r.highlights} />”
          </p>
        )}
        <div className="mt-2"><SaveButton asin={r.asin} compact /></div>
      </div>
    </article>
  );
}
