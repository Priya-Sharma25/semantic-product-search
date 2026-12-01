import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CATEGORY_OPTIONS, errorMessage, getStats } from "../api/client.js";
import SearchBar from "../components/SearchBar.jsx";
import { MODEL_LABELS, useModels } from "../lib/models.js";

const EXAMPLES = [
  "quiet dishwasher for a small apartment",
  "sunscreen that doesn't leave a white cast",
  "relaxing game to play with kids",
  "hair oil for frizz in humidity",
  "controller without stick drift",
];

export default function Home() {
  const nav = useNavigate();
  const [stats, setStats] = useState(null);
  const [error, setError] = useState(null);
  const [model, setModel] = useState("w2v");
  const [k, setK] = useState(10);
  const [category, setCategory] = useState("");
  const models = useModels();

  useEffect(() => { getStats().then(setStats).catch((e) => setError(errorMessage(e))); }, []);

  const go = (q) => {
    const p = new URLSearchParams({ q, k: String(k), model });
    if (category) p.set("category", category);
    nav(`/search?${p}`);
  };

  return (
    <div className="mx-auto max-w-3xl px-4 py-16">
      <div className="text-center">
        <h1 className="text-4xl font-bold tracking-tight">What are you looking for?</h1>
        <p className="mt-2 text-muted">Describe it the way you would to a friend. ReviewLens matches the meaning of your words to what reviewers say.</p>
      </div>
      <div className="mt-8"><SearchBar onSubmit={go} autoFocus /></div>

      <div className="mt-4 flex flex-wrap items-center justify-center gap-3 text-sm">
        <span className="text-muted">Model</span>
        <div className="seg" role="group" aria-label="Search model">
          {models.map((id) => (
            <button key={id} type="button" aria-pressed={model === id} onClick={() => setModel(id)}>{id === "bm25" ? "BM25 keywords" : MODEL_LABELS[id]}</button>
          ))}
        </div>
        <span className="text-muted">Top-K</span>
        <div className="seg" role="group" aria-label="Number of results">
          {[5, 10, 20].map((n) => <button key={n} type="button" aria-pressed={k === n} onClick={() => setK(n)}>{n}</button>)}
        </div>
        <label className="sr-only" htmlFor="home-category">Category</label>
        <select id="home-category" value={category} onChange={(e) => setCategory(e.target.value)}
          className="field py-1 text-xs">
          {CATEGORY_OPTIONS.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
        </select>
      </div>

      <div className="mt-6 flex flex-wrap justify-center gap-2">
        <span className="text-sm text-muted">Try:</span>
        {EXAMPLES.map((e) => (
          <button key={e} onClick={() => go(e)} className="chip border border-accent-line bg-surface hover:bg-primary-soft">{e}</button>
        ))}
      </div>

      <section className="mt-12" aria-label="Index statistics">
        {error ? (
          <p className="card p-4 text-center text-sm text-muted">{error}</p>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {[["Products indexed", stats?.products], ["Reviews", stats?.reviews], ["Vocabulary", stats?.vocabulary]].map(([label, v]) => (
              <div key={label} className="card p-4">
                <div className="eyebrow">{label}</div>
                <div className="mt-1 font-display text-2xl font-bold tabular-nums text-heading">{v == null ? "…" : v.toLocaleString()}</div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
