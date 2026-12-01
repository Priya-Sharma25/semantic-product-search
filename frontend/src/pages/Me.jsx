import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { clearHistory, deleteHistoryItem, errorMessage, getHistory, getSaved } from "../api/client.js";
import { Stars, Thumb } from "../components/ResultCard.jsx";
import SaveButton from "../components/SaveButton.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { MODEL_LABELS } from "../lib/models.js";

const when = (iso) => new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

export default function Me() {
  const { user, savedIds } = useAuth();
  const nav = useNavigate();
  const [tab, setTab] = useState("history");
  const [history, setHistory] = useState(null);
  const [saved, setSaved] = useState(null);
  const [error, setError] = useState(null);
  const [confirmClear, setConfirmClear] = useState(false);

  useEffect(() => {
    if (!user) return;
    getHistory().then(setHistory).catch((e) => setError(errorMessage(e)));
  }, [user]);
  useEffect(() => {
    if (!user) return;
    getSaved().then(setSaved).catch((e) => setError(errorMessage(e)));
  }, [user, savedIds]);

  if (!user) {
    return (
      <div className="mx-auto max-w-md px-4 py-20 text-center">
        <h1 className="text-2xl font-bold">History and saved products</h1>
        <p className="mt-2 text-muted">Sign in to see your past searches and the products you saved.</p>
        <Link to="/login" state={{ from: "/me" }} className="btn btn-primary mt-6">Sign in</Link>
      </div>
    );
  }

  const remove = async (id) => {
    await deleteHistoryItem(id);
    setHistory((h) => h.filter((x) => x.id !== id));
  };
  const clearAll = async () => {
    await clearHistory();
    setHistory([]);
    setConfirmClear(false);
  };
  const rerun = (h) => {
    const p = new URLSearchParams({ q: h.query, model: h.model, k: "10" });
    if (h.category) p.set("category", h.category);
    nav(`/search?${p}`);
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      <h1 className="text-3xl font-bold">Your ReviewLens</h1>
      <p className="text-sm text-muted">Signed in as {user.email}. Only you can see this page.</p>
      <div className="seg mt-6" role="group" aria-label="Choose list">
        <button aria-pressed={tab === "history"} onClick={() => setTab("history")}>Recent searches{history ? ` (${history.length})` : ""}</button>
        <button aria-pressed={tab === "saved"} onClick={() => setTab("saved")}>Saved products{saved ? ` (${saved.length})` : ""}</button>
      </div>
      {error && <p className="card mt-4 p-4 text-sm">{error}</p>}

      {tab === "history" && history && (
        <section className="card mt-4 overflow-x-auto">
          {history.length === 0 ? (
            <p className="p-6 text-sm text-muted">No searches yet. Your searches appear here while you're signed in.</p>
          ) : (
            <table className="w-full text-sm">
              <thead><tr className="border-b border-line text-left">
                <th className="eyebrow p-3">Query</th><th className="eyebrow p-3">Model</th><th className="eyebrow p-3">Results</th>
                <th className="eyebrow p-3">When</th><th className="p-3" />
              </tr></thead>
              <tbody>
                {history.map((h) => (
                  <tr key={h.id} className="border-b border-line last:border-0">
                    <td className="p-3 font-medium text-heading">{h.query}</td>
                    <td className="p-3">{MODEL_LABELS[h.model] || h.model}</td>
                    <td className="p-3 tabular-nums">{h.results}</td>
                    <td className="p-3 text-muted">{when(h.created_at)}</td>
                    <td className="whitespace-nowrap p-3 text-right">
                      <button className="btn btn-primary px-2 py-0.5 text-xs" onClick={() => rerun(h)}>Run again</button>{" "}
                      <button className="btn px-2 py-0.5 text-xs" onClick={() => remove(h.id)} aria-label={`Delete ${h.query}`}>Delete</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {history.length > 0 && (
            <div className="flex items-center justify-end gap-2 border-t border-line p-3 text-sm">
              {confirmClear ? (
                <>
                  <span>Delete all {history.length} searches? This can't be undone.</span>
                  <button className="btn" onClick={() => setConfirmClear(false)}>Keep</button>
                  <button className="btn border-red-300 text-red-800" onClick={clearAll}>Delete all</button>
                </>
              ) : (
                <button className="btn" onClick={() => setConfirmClear(true)}>Clear history</button>
              )}
            </div>
          )}
        </section>
      )}

      {tab === "saved" && saved && (
        <section className="mt-4">
          {saved.length === 0 ? (
            <p className="card p-6 text-sm text-muted">Nothing saved yet. Use ☆ Save on any result or product page.</p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {saved.map((p) => (
                <article key={p.asin} className="card flex gap-3 p-3">
                  <Thumb src={p.image_url} className="h-20 w-20 shrink-0" />
                  <div className="min-w-0">
                    <Link to={`/product/${p.asin}`} className="line-clamp-2 text-sm font-semibold text-heading hover:underline">{p.title}</Link>
                    <div className="mt-1 text-xs text-muted"><Stars value={p.rating} /> {p.category_label}</div>
                    <div className="mt-2"><SaveButton asin={p.asin} compact /></div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
