import { useEffect, useState } from "react";
import { errorMessage, getAnalogy, getEmbeddingInfo, getNeighbours, getProjection } from "../api/client.js";
import { HBars, WordMap } from "../components/charts.jsx";

const GROUPS = {
  "All Beauty": { fill: "rgb(var(--chart-lavender))", stroke: "rgb(122 98 200)" },
  Appliances: { fill: "rgb(var(--chart-mint))", stroke: "rgb(var(--mark))" },
  "Video Games": { fill: "rgb(var(--chart-sky))", stroke: "rgb(63 120 192)" },
};
const SAMPLE_ANALOGIES = [
  { pos: ["lipstick", "eyes"], neg: ["lips"] },
  { pos: ["dishwasher", "clothes"], neg: ["dishes"] },
  { pos: ["controller", "pc"], neg: ["console"] },
];

export default function Explorer() {
  const [word, setWord] = useState("frizz");
  const [nb, setNb] = useState(null);
  const [nbError, setNbError] = useState(null);
  const [a, setA] = useState({ pos1: "lipstick", neg: "lips", pos2: "eyes" });
  const [an, setAn] = useState(null);
  const [anError, setAnError] = useState(null);
  const [points, setPoints] = useState(null);
  const [info, setInfo] = useState(null);

  const lookup = (w) => {
    setWord(w); setNbError(null);
    getNeighbours(w, 8).then(setNb).catch((e) => { setNb(null); setNbError(errorMessage(e)); });
  };
  const solve = (pos, neg) => {
    setAnError(null);
    getAnalogy(pos, neg).then(setAn).catch((e) => { setAn(null); setAnError(errorMessage(e)); });
  };

  useEffect(() => {
    lookup("frizz");
    solve(["lipstick", "eyes"], ["lips"]);
    getProjection().then(setPoints).catch(() => setPoints([]));
    getEmbeddingInfo().then(setInfo).catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <h1 className="text-3xl font-bold">Embedding explorer</h1>
      <p className="mt-1 text-sm text-muted">See what Word2Vec learned from 2.7 million reviews: which words it puts close together, and why.</p>
      {info && (
        <div className="mt-4 flex flex-wrap gap-2 text-xs">
          <span className="chip">{info.model.architecture}</span>
          <span className="chip">{info.vector_size} dimensions</span>
          <span className="chip">window {info.model.window}</span>
          <span className="chip">{info.vocabulary.toLocaleString()} words and phrases</span>
          <span className="chip">{(info.model.corpus_words / 1e6).toFixed(0)}M training words</span>
          {info.part_weights && <span className="chip">product vector: title ×{info.part_weights.title}, reviews ×{info.part_weights.reviews}</span>}
        </div>
      )}

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <section className="card p-5">
          <h2 className="text-lg font-bold">Nearest words</h2>
          <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (word.trim()) lookup(word.trim()); }}>
            <label htmlFor="nb-word" className="sr-only">Word</label>
            <input id="nb-word" className="field flex-1" value={word} onChange={(e) => setWord(e.target.value)} placeholder="e.g. laggy" />
            <button className="btn btn-primary">Find</button>
          </form>
          <div className="mt-2 flex flex-wrap gap-1.5 text-xs">
            {["laggy", "loud", "moisturizer", "cast", "light"].map((w) => (
              <button key={w} className="chip border border-accent-line bg-surface" onClick={() => lookup(w)}>{w}</button>
            ))}
          </div>
          {nbError && <p className="mt-3 text-sm">{nbError}</p>}
          {nb && <div className="mt-3"><HBars rows={nb.neighbours.map((n) => ({ label: n.word, value: n.score, series: "w2v" }))} /></div>}
        </section>

        <section className="card p-5">
          <h2 className="text-lg font-bold">Analogy: A − B + C</h2>
          <p className="text-xs text-muted">The 2013 paper's test: “king − man + woman ≈ queen”, here with shopping words.</p>
          <form className="mt-3 flex flex-wrap items-center gap-2 text-sm" onSubmit={(e) => { e.preventDefault(); solve([a.pos1, a.pos2], [a.neg]); }}>
            <input aria-label="A" className="field w-28" value={a.pos1} onChange={(e) => setA({ ...a, pos1: e.target.value })} />
            <span>−</span>
            <input aria-label="B" className="field w-28" value={a.neg} onChange={(e) => setA({ ...a, neg: e.target.value })} />
            <span>+</span>
            <input aria-label="C" className="field w-28" value={a.pos2} onChange={(e) => setA({ ...a, pos2: e.target.value })} />
            <button className="btn btn-primary">=</button>
          </form>
          <div className="mt-2 flex flex-wrap gap-1.5 text-xs">
            {SAMPLE_ANALOGIES.map((s) => (
              <button key={s.pos.join()} className="chip border border-accent-line bg-surface"
                onClick={() => { setA({ pos1: s.pos[0], neg: s.neg[0], pos2: s.pos[1] }); solve(s.pos, s.neg); }}>
                {s.pos[0]} − {s.neg[0]} + {s.pos[1]}
              </button>
            ))}
          </div>
          {anError && <p className="mt-3 text-sm">{anError}</p>}
          {an && <div className="mt-3"><HBars rows={an.results.map((n) => ({ label: n.word, value: n.score, series: "sky" }))} /></div>}
        </section>
      </div>

      <section className="card mt-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-bold">Word map</h2>
          <div className="flex gap-4 text-xs">
            {Object.entries(GROUPS).map(([g, c]) => (
              <span key={g} className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-full" style={{ background: c.fill, border: `1px solid ${c.stroke}` }} />{g}</span>
            ))}
          </div>
        </div>
        <p className="text-xs text-muted">Seed words from each category and their nearest neighbours, squeezed from 200 dimensions to 2 with t-SNE. Hover a dot to read it; click to look it up.</p>
        {points === null ? <p className="mt-4 text-sm text-muted">Building the map…</p>
          : points.length === 0 ? <p className="mt-4 text-sm text-muted">The map isn't available for this model.</p>
          : <div className="mt-3"><WordMap points={points} colors={GROUPS} onPick={lookup} /></div>}
      </section>
    </div>
  );
}
