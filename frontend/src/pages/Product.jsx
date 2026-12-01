import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { errorMessage, getProduct, getSimilar } from "../api/client.js";
import Highlight from "../components/Highlight.jsx";
import { Stars, Thumb } from "../components/ResultCard.jsx";
import SaveButton from "../components/SaveButton.jsx";

export default function Product() {
  const { asin } = useParams();
  const [params] = useSearchParams();
  const q = params.get("q") || "";
  const nav = useNavigate();
  const [p, setP] = useState(null);
  const [similar, setSimilar] = useState([]);
  const [error, setError] = useState(null);

  useEffect(() => {
    setP(null); setError(null);
    getProduct(asin, q).then(setP).catch((e) => setError(errorMessage(e)));
    getSimilar(asin).then(setSimilar).catch(() => setSimilar([]));
  }, [asin, q]);

  if (error) return <div className="mx-auto max-w-5xl px-4 py-10"><p className="card p-4">{error}</p></div>;
  if (!p) return <div className="mx-auto max-w-5xl px-4 py-10 text-muted">Loading product…</div>;

  return (
    <div className="mx-auto max-w-5xl space-y-8 px-4 py-6">
      <button className="text-sm text-muted hover:text-ink" onClick={() => nav(-1)}>← Back</button>
      <section className="grid gap-6 sm:grid-cols-[12rem_minmax(0,1fr)]">
        <Thumb src={p.image_url} className="aspect-square w-48 max-w-full" />
        <div className="min-w-0 space-y-2">
          <h1 className="text-2xl font-semibold">{p.title}</h1>
          <div className="flex flex-wrap gap-x-3 text-sm text-muted">
            <Stars value={p.rating} />
            {p.rating != null && <span>{p.rating.toFixed(1)} · {p.rating_count.toLocaleString()} ratings</span>}
            {p.price != null && <span>${p.price.toFixed(2)}</span>}
            <span>{p.categories || p.category_label}</span>
          </div>
          {p.store && <p className="text-sm text-muted">by {p.store}</p>}
          <div className="pt-1"><SaveButton asin={p.asin} /></div>
          {p.themes.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 pt-1 text-xs">
              <span className="text-muted">Reviewers talk about</span>
              {p.themes.map((t) => <span key={t} className="chip">{t}</span>)}
            </div>
          )}
          {p.features && <p className="max-w-prose pt-2 text-sm">{p.features}</p>}
        </div>
      </section>

      <section>
        <h2 className="text-lg font-semibold">{q ? <>Reviews closest to “{q}”</> : "Most helpful reviews"}</h2>
        <div className="mt-3 space-y-3">
          {p.reviews.map((r, i) => (
            <article key={i} className="card p-4">
              <div className="flex flex-wrap items-center gap-x-3 text-xs text-muted">
                <Stars value={r.rating} />
                {r.title && <span className="font-semibold text-heading">{r.title}</span>}
                {r.verified && <span>Verified purchase</span>}
                {r.helpful_vote > 0 && <span>{r.helpful_vote} found helpful</span>}
                {r.similarity != null && <span className="ml-auto font-mono">similarity {r.similarity.toFixed(2)}</span>}
              </div>
              <p className="mt-2 text-sm leading-relaxed"><Highlight text={r.text} words={r.highlights} /></p>
            </article>
          ))}
        </div>
      </section>

      {similar.length > 0 && (
        <section>
          <h2 className="text-lg font-semibold">Similar products</h2>
          <p className="text-xs text-muted">Nearest neighbours in the embedding space</p>
          <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {similar.map((s) => (
              <Link key={s.asin} to={`/product/${s.asin}${q ? `?q=${encodeURIComponent(q)}` : ""}`} className="card p-3 transition hover:border-accent">
                <Thumb src={s.image_url} className="aspect-[4/3] w-full" />
                <div className="mt-2 line-clamp-2 text-sm font-medium">{s.title}</div>
                <div className="mt-1 font-mono text-xs text-muted">{s.score.toFixed(2)} · {s.category_label}</div>
              </Link>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
