import { useEffect, useState } from "react";
import { getStats } from "../api/client.js";

export const MODEL_LABELS = { w2v: "Word2Vec", bm25: "BM25", sbert: "SBERT" };

/** Size of the full research index the evaluation results were measured on (development machine). */
export const FULL_INDEX_PRODUCTS = 126599;

let statsPromise = null;
/** /api/stats, fetched once and shared by every page. Resolves to null if the server is unreachable. */
export function loadStats() {
  if (!statsPromise) {
    statsPromise = getStats().catch(() => { statsPromise = null; return null; });
  }
  return statsPromise;
}

/** Server stats: product count, models available, and `lite` on the small deployment index. */
export function useStats() {
  const [stats, setStats] = useState(null);
  useEffect(() => {
    let live = true;
    loadStats().then((s) => { if (live) setStats(s); });
    return () => { live = false; };
  }, []);
  return stats;
}

/** Models the server offers right now (Sentence-BERT appears only when it is installed). */
export function useModels() {
  return useStats()?.models_available || ["w2v", "bm25"];
}
