import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getEvalSummary, getStats } from "../api/client.js";
import LiteNotice from "../components/LiteNotice.jsx";

const STEPS = [
  ["Read the reviews", "2.7 million Amazon reviews (All Beauty, Appliances, Video Games) are cleaned and split into words. Common phrases such as “white cast” become single tokens."],
  ["Learn word meaning", "Word2Vec (skip-gram, Mikolov et al. 2013) learns a 200-number vector for each of 91,000 words, so words used in similar contexts — “frizz” and “flyaways” — end up close together."],
  ["Describe each product", "A product's vector is a weighted average of its words: the title counts most, its reviews a little. Very common words count less (SIF weighting)."],
  ["Search by meaning", "Your query becomes a vector in the same way. Products are ranked by cosine similarity with one matrix product — a median of 13 ms for the full index of 126,599 products."],
  ["Explain the match", "Each result shows the review sentence closest to your query and highlights the words that link them."],
];

export default function About() {
  const [stats, setStats] = useState(null);
  const [ev, setEv] = useState(null);
  useEffect(() => {
    getStats().then(setStats).catch(() => {});
    getEvalSummary().then(setEv).catch(() => {});
  }, []);
  const m = Object.fromEntries((ev?.models || []).map((x) => [x.model, x]));

  return (
    <div className="mx-auto max-w-4xl px-4 py-10">
      <p className="eyebrow">About</p>
      <h1 className="mt-1 text-4xl font-bold">How ReviewLens works</h1>
      <p className="mt-3 max-w-prose text-lg text-muted">
        ReviewLens finds products by what reviewers say about them. You describe a need in your own words; it returns the
        products whose reviews mean the same thing, even when they use different words.
      </p>

      <ol className="mt-8 space-y-4">
        {STEPS.map(([title, text], i) => (
          <li key={title} className="card flex gap-4 p-5">
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-accent font-display font-bold text-heading">{i + 1}</span>
            <div><h2 className="text-lg font-bold">{title}</h2><p className="mt-1 text-sm">{text}</p></div>
          </li>
        ))}
      </ol>

      <section className="mt-10 grid gap-4 sm:grid-cols-3">
        <div className="card p-4"><div className="eyebrow">Products in this index</div><div className="font-display text-2xl font-bold text-heading">{stats ? stats.products.toLocaleString() : "…"}</div></div>
        <div className="card p-4"><div className="eyebrow">Reviews indexed</div><div className="font-display text-2xl font-bold text-heading">{stats ? stats.reviews.toLocaleString() : "…"}</div></div>
        <div className="card p-4"><div className="eyebrow">Vocabulary</div><div className="font-display text-2xl font-bold text-heading">{stats ? stats.vocabulary.toLocaleString() : "…"}</div></div>
      </section>
      <LiteNotice page="about" />

      <section className="card mt-6 p-6">
        <h2 className="text-xl font-bold">How we measure it</h2>
        <p className="mt-2 text-sm">
          150 shopper queries (50 per category) were labeled with written rules over product titles and checked by a human
          reviewer. 78 development queries are used for tuning; 72 test queries are held back for the final report.
        </p>
        {m.w2v && (
          <table className="mt-4 w-full max-w-md text-sm">
            <thead><tr className="border-b border-line text-left"><th className="eyebrow py-2">Development queries (full index)</th><th className="eyebrow py-2 text-right">Recall@10</th><th className="eyebrow py-2 text-right">MRR</th></tr></thead>
            <tbody>
              {["w2v", "sbert", "bm25"].filter((k) => m[k]).map((k) => (
                <tr key={k} className="border-b border-line last:border-0">
                  <td className="py-2">{{ w2v: "Word2Vec (this app)", bm25: "BM25 keyword baseline", sbert: "Sentence-BERT (comparison)" }[k]}</td>
                  <td className="py-2 text-right font-mono">{m[k].recall_at_10.toFixed(3)}</td>
                  <td className="py-2 text-right font-mono">{m[k].mrr.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p className="mt-3 text-sm"><Link className="text-primary underline" to="/dashboard">Open the evaluation dashboard →</Link></p>
      </section>

      <section className="card mt-6 p-6">
        <h2 className="text-xl font-bold">Known limits</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
          <li>Word2Vec gives each word one vector, so senses mix: “cast” means film cast, white cast (sunscreen) and cast iron.</li>
          <li>Opposites share contexts, so “quiet” and “loud” sit close together.</li>
          <li>Exact part numbers and brand names are matched better by keyword search (BM25).</li>
          <li>Relevance labels are judged from titles, which favours title-heavy ranking in the metrics.</li>
        </ul>
      </section>

      <section className="mt-6 text-sm text-muted">
        <h2 className="text-base font-bold text-heading">References</h2>
        <ul className="mt-2 space-y-1">
          <li>Mikolov, Chen, Corrado, Dean (2013). Efficient Estimation of Word Representations in Vector Space. arXiv:1301.3781.</li>
          <li>Hou et al. (2024). Bridging Language and Items for Retrieval and Recommendation (Amazon Reviews 2023). arXiv:2403.03952.</li>
          <li>Arora, Liang, Ma (2017). A Simple but Tough-to-Beat Baseline for Sentence Embeddings. ICLR.</li>
          <li>Reimers, Gurevych (2019). Sentence-BERT. EMNLP.</li>
        </ul>
      </section>
    </div>
  );
}
