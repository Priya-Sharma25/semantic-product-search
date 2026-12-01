import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { errorMessage, getEvalQueries, getEvalSummary, runEval } from "../api/client.js";
import { GroupedBars, HBars, LineChart, SERIES } from "../components/charts.jsx";
import LiteNotice from "../components/LiteNotice.jsx";
import { useAuth } from "../context/AuthContext.jsx";

const CAT = { All_Beauty: "All Beauty", Appliances: "Appliances", Video_Games: "Video Games" };
const STYLE = { keyword: "Keyword", descriptive: "Descriptive", problem: "Problem" };
const MODEL = { w2v: "Word2Vec", bm25: "BM25", sbert: "SBERT" };

function Tile({ label, value, note, tone }) {
  return (
    <div className="card p-4">
      <div className="eyebrow">{label}</div>
      <div className="mt-1 font-display text-3xl font-bold tabular-nums text-heading">{value}</div>
      {note && <div className={`mt-1 text-xs ${tone === "good" ? "text-primary" : "text-muted"}`}>{note}</div>}
    </div>
  );
}

function Legend({ keys }) {
  return (
    <div className="flex gap-4 text-xs">
      {keys.map((k) => (
        <span key={k} className="flex items-center gap-1.5">
          <span className="h-3 w-3 rounded-sm" style={{ background: SERIES[k].fill, border: `1px solid ${SERIES[k].stroke}` }} />{MODEL[k]}
        </span>
      ))}
    </div>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const [summary, setSummary] = useState(null);
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [running, setRunning] = useState(false);
  const [modelFilter, setModelFilter] = useState("w2v");

  const load = () => {
    setError(null);
    getEvalSummary().then(setSummary).catch((e) => setError(errorMessage(e)));
    getEvalQueries().then(setRows).catch(() => setRows([]));
  };
  useEffect(load, []);

  const run = async () => {
    setRunning(true); setError(null);
    try { setSummary(await runEval()); getEvalQueries().then(setRows); } catch (e) { setError(errorMessage(e)); } finally { setRunning(false); }
  };

  const m = useMemo(() => Object.fromEntries((summary?.models || []).map((x) => [x.model, x])), [summary]);
  const visibleRows = (rows || []).filter((r) => r.model === modelFilter);
  const keys = ["w2v", "bm25", "sbert"].filter((k) => m[k]);

  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold">Evaluation dashboard</h1>
          <p className="mt-1 text-sm text-muted">
            Recall@10 and MRR on the {summary?.models?.[0]?.queries ?? 78} development queries.
            The 72 test queries are held out for the final report.
          </p>
        </div>
        {user?.role === "analyst" && (
          <button className="btn btn-primary" onClick={run} disabled={running}>{running ? "Running…" : "Run evaluation"}</button>
        )}
      </div>
      <LiteNotice page="dashboard" />
      {error && <p className="card mt-4 p-4 text-sm">{error}</p>}
      {summary && (
        <>
          <p className="mt-2 text-xs text-muted">
            Last run {new Date(summary.created).toLocaleString()} · index “{summary.index}” · label version {summary.label_version}
          </p>
          <section className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Headline metrics">
            <Tile label="Word2Vec Recall@10" value={m.w2v?.recall_at_10.toFixed(3)} note={`BM25 ${m.bm25?.recall_at_10.toFixed(3)} · best possible ${m.w2v?.recall_ceiling?.toFixed(3)}`} />
            <Tile label="Word2Vec MRR" value={m.w2v?.mrr.toFixed(3)} tone={m.w2v?.mrr >= m.bm25?.mrr ? "good" : undefined}
              note={`BM25 ${m.bm25?.mrr.toFixed(3)} · ${m.w2v?.mrr >= m.bm25?.mrr ? "Word2Vec ahead" : "BM25 ahead"}`} />
            <Tile label="Queries" value={m.w2v?.queries} note="development split" />
            <Tile label="Median latency" value={`${m.w2v?.median_ms} ms`} note={`BM25 ${m.bm25?.median_ms} ms`} />
          </section>

          <div className="mt-5 grid gap-4 lg:grid-cols-2">
            <section className="card p-5">
              <div className="flex items-center justify-between"><h2 className="text-lg font-bold">MRR by category</h2><Legend keys={keys} /></div>
              <GroupedBars groups={Object.values(CAT)} max={1}
                series={keys.map((k) => ({ key: k, values: Object.keys(CAT).map((c) => summary.by_category[k]?.[c]?.mrr ?? 0) }))} />
            </section>
            <section className="card p-5">
              <div className="flex items-center justify-between"><h2 className="text-lg font-bold">Recall@K, K = 1 to 20</h2><Legend keys={keys} /></div>
              <LineChart series={keys.map((k) => ({ key: k, values: summary.recall_curve[k] || [] }))} />
              <p className="text-xs text-muted">The dashed line marks K = 10. Recall keeps rising past 10 because each query has many relevant products.</p>
            </section>
            <section className="card p-5">
              <div className="flex items-center justify-between"><h2 className="text-lg font-bold">MRR by query style</h2><Legend keys={keys} /></div>
              <GroupedBars groups={Object.values(STYLE)} max={1}
                series={keys.map((k) => ({ key: k, values: Object.keys(STYLE).map((st) => summary.by_style[k]?.[st]?.mrr ?? 0) }))} />
            </section>
            {summary.experiments.map((ex) => (
              <section key={ex.id} className="card p-5">
                <h2 className="text-lg font-bold">{ex.title}</h2>
                <p className="mb-2 text-xs text-muted">MRR on dev queries (from the tuning experiments)</p>
                <HBars rows={ex.rows.map((r) => ({ label: r.system, value: r.mrr, series: r.system.toLowerCase().startsWith("bm25") ? "bm25" : "w2v" }))} />
              </section>
            ))}
          </div>

          <section className="card mt-4 p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-lg font-bold">Per-query results, worst first</h2>
              <div className="seg" role="group" aria-label="Model">
                {keys.map((k) => <button key={k} aria-pressed={modelFilter === k} onClick={() => setModelFilter(k)}>{MODEL[k]}</button>)}
              </div>
            </div>
            <div className="mt-3 max-h-[28rem] overflow-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-surface"><tr className="border-b border-line text-left">
                  <th className="eyebrow p-2">Query</th><th className="eyebrow p-2">Category</th><th className="eyebrow p-2">Style</th>
                  <th className="eyebrow p-2 text-right">Recall@10</th><th className="eyebrow p-2 text-right">RR</th><th className="eyebrow p-2">First hit</th>
                </tr></thead>
                <tbody>
                  {visibleRows.map((r) => (
                    <tr key={`${r.id}-${r.model}`} className="border-b border-line last:border-0">
                      <td className="p-2"><Link className="text-heading hover:underline" to={`/compare?q=${encodeURIComponent(r.query)}`}>{r.query}</Link></td>
                      <td className="p-2 text-muted">{CAT[r.category]}</td>
                      <td className="p-2 text-muted">{STYLE[r.style]}</td>
                      <td className="p-2 text-right font-mono">{r.recall_at_10.toFixed(2)}</td>
                      <td className="p-2 text-right font-mono">{r.reciprocal_rank.toFixed(2)}</td>
                      <td className="p-2">{r.first_hit ? <span className={r.first_hit === 1 ? "pill-ok" : "pill-no"}>#{r.first_hit}</span> : <span className="pill-no">miss</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
