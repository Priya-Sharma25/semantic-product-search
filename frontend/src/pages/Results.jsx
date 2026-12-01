import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { CATEGORY_OPTIONS, errorMessage, search } from "../api/client.js";
import ResultCard from "../components/ResultCard.jsx";
import SearchBar from "../components/SearchBar.jsx";
import { MODEL_LABELS, useModels } from "../lib/models.js";

const num = (v) => (v === null || v === "" ? undefined : Number(v));

export default function Results() {
  const [params, setParams] = useSearchParams();
  const nav = useNavigate();
  const q = params.get("q") || "";
  const model = params.get("model") || "w2v";
  const k = Number(params.get("k") || 10);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const models = useModels();

  useEffect(() => {
    if (!q) return;
    let current = true;   // a newer search replaces this one; ignore its late answer
    setLoading(true);
    setError(null);
    search({
      q, k, model, category: params.get("category") || undefined,
      min_rating: num(params.get("min_rating")), min_reviews: num(params.get("min_reviews")), max_price: num(params.get("max_price")),
    })
      .then((d) => { if (current) setData(d); })
      .catch((e) => { if (current) setError(errorMessage(e)); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [params]); // eslint-disable-line react-hooks/exhaustive-deps

  const update = (key, value) => {
    const p = new URLSearchParams(params);
    if (value === "" || value == null) p.delete(key); else p.set(key, String(value));
    setParams(p);
  };

  return (
    <div className="mx-auto max-w-6xl px-4 py-6">
      <SearchBar initial={q} size="sm" onSubmit={(v) => update("q", v)} />
      <div className="mt-6 grid gap-8 md:grid-cols-[13rem_minmax(0,1fr)]">
        <aside className="card h-fit space-y-5 p-4 text-sm" aria-label="Filters">
          <Filter label="Model">
            <div className="seg" role="group">
              {models.map((id) => (
                <button key={id} aria-pressed={model === id} onClick={() => update("model", id)}>{MODEL_LABELS[id]}</button>
              ))}
            </div>
          </Filter>
          <Filter label="Top-K">
            <div className="seg" role="group">
              {[5, 10, 20].map((n) => <button key={n} aria-pressed={k === n} onClick={() => update("k", n)}>{n}</button>)}
            </div>
          </Filter>
          <Filter label="Category">
            <select id="f-category" value={params.get("category") || ""} onChange={(e) => update("category", e.target.value)}
              className="field w-full">
              {CATEGORY_OPTIONS.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
            </select>
          </Filter>
          <Filter label="Minimum rating">
            <select id="f-rating" value={params.get("min_rating") || ""} onChange={(e) => update("min_rating", e.target.value)}
              className="field w-full">
              <option value="">Any</option><option value="3">3★ and up</option><option value="4">4★ and up</option><option value="4.5">4.5★ and up</option>
            </select>
          </Filter>
          <Filter label="Minimum ratings count">
            <select id="f-reviews" value={params.get("min_reviews") || ""} onChange={(e) => update("min_reviews", e.target.value)}
              className="field w-full">
              <option value="">Any</option><option value="10">10+</option><option value="50">50+</option><option value="500">500+</option>
            </select>
          </Filter>
          <Filter label="Maximum price ($)">
            <input id="f-price" type="number" min="1" placeholder="No limit" defaultValue={params.get("max_price") || ""}
              onBlur={(e) => update("max_price", e.target.value)} onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
              className="field w-full" />
          </Filter>
        </aside>

        <section aria-live="polite">
          {error && <p className="card p-4 text-sm">{error}</p>}
          {loading && !data && <Skeleton />}
          {data && !error && (
            <div className={loading ? "opacity-60" : ""}>
              <p className="text-xs text-muted">
                Top {data.results.length} of {data.candidates.toLocaleString()} products · {MODEL_LABELS[data.model]} · {data.took_ms} ms
              </p>
              {data.fallback && <p className="mt-2 rounded-lg border border-accent-line bg-primary-soft px-3 py-2 text-sm text-heading">{data.fallback}</p>}
              {data.unknown_words.length > 0 && (
                <p className="mt-2 text-xs text-muted">Not in the vocabulary, so ignored: {data.unknown_words.join(", ")}</p>
              )}
              {data.expanded.length > 0 && (
                <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-muted">Understood as</span>
                  {data.expanded.map((w) => (
                    <span key={w.word} className="chip">{w.word} <span className="font-mono text-[0.7rem] text-muted">{w.score.toFixed(2)}</span></span>
                  ))}
                </div>
              )}
              {data.results.length === 0 ? (
                <p className="card mt-4 p-6 text-sm">{data.message || "No products matched. Try fewer filters or different words."}</p>
              ) : (
                <div className="card mt-3 px-4">
                  {data.results.map((r) => <ResultCard key={r.asin} r={r} query={q} model={data.model} />)}
                </div>
              )}
              {data.results.length > 0 && (
                <button className="btn mt-4" onClick={() => nav(`/compare?q=${encodeURIComponent(q)}`)}>Compare models for this query →</button>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

function Filter({ label, children }) {
  return (
    <div>
      <div className="eyebrow mb-1.5">{label}</div>
      {children}
    </div>
  );
}

function Skeleton() {
  return (
    <div className="space-y-4" aria-label="Loading results">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="flex animate-pulse gap-3 border-b border-line py-4">
          <div className="h-16 w-16 rounded-md bg-sunk" />
          <div className="flex-1 space-y-2"><div className="h-4 w-2/3 rounded bg-sunk" /><div className="h-3 w-1/3 rounded bg-sunk" /><div className="h-3 w-5/6 rounded bg-sunk" /></div>
        </div>
      ))}
    </div>
  );
}
