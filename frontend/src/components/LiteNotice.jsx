import { FULL_INDEX_PRODUCTS, useStats } from "../lib/models.js";

const fmt = (n) => n.toLocaleString("en-US");

/**
 * Shown only on the small deployment index (stats.lite), so visitors don't mistake the research results,
 * measured on the full index, for the index they are searching.
 */
export default function LiteNotice({ page }) {
  const stats = useStats();
  if (!stats?.lite) return null;
  const here = fmt(stats.products), full = fmt(FULL_INDEX_PRODUCTS);
  const text = {
    dashboard: <>
      <b>Research results from the full index.</b> Every number on this page was measured on the development machine with
      the full index of {full} products, including Sentence-BERT. This online demo searches a smaller index of {here} products
      without Sentence-BERT so it fits the free hosting tier, so live search results can differ.
    </>,
    compare: <>
      <b>Smaller demo index.</b> The ✓ / ✗ labels and relevant-product counts come from the full {full}-product index; this
      demo holds {here} products, so some relevant products are missing here and Recall@10 reads lower than in the
      research results.
    </>,
    about: <>
      <b>You are using the online demo.</b> It searches {here} of the {full} products (the most-reviewed in each category)
      to fit the free hosting tier, and Sentence-BERT is not available. The evaluation results below were measured on the
      full index.
    </>,
  }[page];
  return (
    <p role="note" className="card mt-4 border-l-4 border-accent bg-primary-soft p-4 text-sm">{text}</p>
  );
}
