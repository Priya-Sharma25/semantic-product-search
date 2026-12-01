import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { compare, errorMessage } from "../api/client.js";
import { Thumb } from "../components/ResultCard.jsx";
import LiteNotice from "../components/LiteNotice.jsx";
import SearchBar from "../components/SearchBar.jsx";

const NAMES = { w2v: "Word2Vec (semantic)", bm25: "BM25 (keywords)", sbert: "Sentence-BERT (contextual)" };
const EXAMPLES = ["hair oil for frizz in humidity", "controller without stick drift", "quiet dishwasher for a small apartment"];

export default function Compare() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") || "";
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!q) { setData(null); return; }
    setLoading(true); setError(null);
    compare(q).then(setData).catch((e) => setError(errorMessage(e))).finally(() => setLoading(false));
  }, [q]);

  const shared = data ? new Set(data.columns[0].results.map((r) => r.asin).filter((a) => data.columns.slice(1).some((c) => c.results.some((r) => r.asin === a)))) : new Set();

  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <h1 className="text-3xl font-bold">Compare models</h1>
      <p className="mt-1 text-sm text-muted">The same query through semantic search and keyword search, side by side.</p>
      <div className="mt-5"><SearchBar initial={q} size="sm" onSubmit={(v) => setParams({ q: v })} /></div>
      {!q && (
        <div className="mt-4 flex flex-wrap gap-2 text-sm">
          <span className="text-muted">Try a labeled query:</span>
          {EXAMPLES.map((e) => <button key={e} className="chip border border-accent-line bg-surface" onClick={() => setParams({ q: e })}>{e}</button>)}
        </div>
      )}
      {error && <p className="card mt-4 p-4 text-sm">{error}</p>}
      {loading && !data && <p className="mt-6 text-muted">Comparing…</p>}
      {data && (
        <>
          {data.labeled_query && <LiteNotice page="compare" />}
          <div className="mt-4 flex flex-wrap items-center gap-3 text-sm">
            {data.labeled_query ? (
              <span className="chip bg-primary-soft">Labeled query {data.labeled_query} · {data.relevant_total} relevant products · ✓ marks relevant results</span>
            ) : (
              <span className="text-muted">This query isn't in the labeled set, so results aren't marked relevant or not.</span>
            )}
            <span className="text-muted">Word2Vec and BM25 share {data.overlap} of {data.columns[0].results.length} results</span>
          </div>
          <div className={`mt-4 grid gap-4 ${data.columns.length > 2 ? "lg:grid-cols-3" : "md:grid-cols-2"}`}>
            {data.columns.map((col) => (
              <section key={col.model} className={`card p-4 ${col.model === "w2v" ? "ring-2 ring-accent/60" : ""}`}>
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h2 className="text-lg font-bold">{NAMES[col.model]}</h2>
                  <span className="font-mono text-xs text-muted">{col.took_ms} ms</span>
                </div>
                {col.recall_at_10 != null && (
                  <div className="mt-2 flex gap-4 text-sm">
                    <span>Recall@10 <b className="font-mono">{col.recall_at_10.toFixed(2)}</b></span>
                    <span>Reciprocal rank <b className="font-mono">{col.reciprocal_rank.toFixed(2)}</b></span>
                  </div>
                )}
                <ol className="mt-3 space-y-2">
                  {col.results.map((r) => (
                    <li key={r.asin} className="flex items-center gap-3 rounded-lg p-1.5 hover:bg-sunk">
                      <span className="w-5 font-mono text-xs text-muted">{r.rank}</span>
                      <Thumb src={r.image_url} className="h-10 w-10 shrink-0" />
                      <Link to={`/product/${r.asin}?q=${encodeURIComponent(q)}`} className="line-clamp-2 min-w-0 flex-1 text-sm text-heading hover:underline">{r.title}</Link>
                      {shared.has(r.asin) && <span className="chip bg-[rgb(var(--chart-sky))]/40 text-[0.65rem]" title="Word2Vec result also found by another model">shared</span>}
                      {r.relevant === true && <span className="pill-ok" aria-label="relevant">✓</span>}
                      {r.relevant === false && <span className="pill-no" aria-label="not relevant">✗</span>}
                    </li>
                  ))}
                </ol>
              </section>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
