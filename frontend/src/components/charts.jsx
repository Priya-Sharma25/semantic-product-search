// Small SVG charts in the mint theme (no chart library needed).
// Pastel fills carry the series; darker strokes and theme text keep labels readable.
import { useState } from "react";

export const SERIES = {
  w2v: { label: "Word2Vec", fill: "rgb(var(--chart-mint))", stroke: "rgb(var(--mark))" },
  bm25: { label: "BM25", fill: "rgb(var(--chart-lavender))", stroke: "rgb(122 98 200)" },
  sbert: { label: "SBERT", fill: "rgb(var(--chart-sky))", stroke: "rgb(63 120 192)" },
  sky: { label: "", fill: "rgb(var(--chart-sky))", stroke: "rgb(63 120 192)" },
};
const fmt = (v, d = 3) => (v == null ? "–" : Number(v).toFixed(d));

/** Horizontal bars: rows = [{ label, value, series }] */
export function HBars({ rows, max = 1, digits = 3, height = 26 }) {
  const w = 520, labelW = 150, valueW = 52, barW = w - labelW - valueW;
  return (
    <svg viewBox={`0 0 ${w} ${rows.length * height + 6}`} width="100%" role="img"
      aria-label={rows.map((r) => `${r.label} ${fmt(r.value, digits)}`).join(", ")}>
      {rows.map((r, i) => {
        const y = i * height + 3, s = SERIES[r.series] || SERIES.sky, bw = Math.max(0, (r.value / max) * barW);
        return (
          <g key={r.label}>
            <text x={labelW - 8} y={y + height / 2 + 4} textAnchor="end" fontSize="12" fill="rgb(var(--ink))">{r.label}</text>
            <rect x={labelW} y={y + 4} width={barW} height={height - 10} rx="4" fill="rgb(var(--sunk))" />
            <rect x={labelW} y={y + 4} width={bw} height={height - 10} rx="4" fill={s.fill} stroke={s.stroke} strokeWidth="1" />
            <text x={w - 4} y={y + height / 2 + 4} textAnchor="end" fontSize="12" fontFamily="JetBrains Mono, monospace"
              fill="rgb(var(--heading))">{fmt(r.value, digits)}</text>
          </g>
        );
      })}
    </svg>
  );
}

/** Grouped vertical bars: groups = ["All Beauty", ...]; series = [{ key: "w2v", values: [..] }] */
export function GroupedBars({ groups, series, max = 1, digits = 2, height = 200 }) {
  const w = 520, pad = { l: 34, r: 8, t: 10, b: 28 }, ih = height - pad.t - pad.b, iw = w - pad.l - pad.r;
  const gw = iw / groups.length, bw = Math.min(34, (gw - 18) / series.length);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => t * max);
  return (
    <svg viewBox={`0 0 ${w} ${height}`} width="100%" role="img" aria-label="Grouped bar chart">
      {ticks.map((t) => {
        const y = pad.t + ih - (t / max) * ih;
        return (
          <g key={t}>
            <line x1={pad.l} x2={w - pad.r} y1={y} y2={y} stroke="rgb(var(--line))" />
            <text x={pad.l - 6} y={y + 4} textAnchor="end" fontSize="10" fill="rgb(var(--muted))">{t.toFixed(2)}</text>
          </g>
        );
      })}
      {groups.map((g, gi) => {
        const x0 = pad.l + gi * gw + (gw - bw * series.length) / 2;
        return (
          <g key={g}>
            {series.map((s, si) => {
              const v = s.values[gi] ?? 0, h = (v / max) * ih, st = SERIES[s.key] || SERIES.sky;
              return (
                <g key={s.key}>
                  <rect x={x0 + si * bw + 2} y={pad.t + ih - h} width={bw - 4} height={h} rx="3" fill={st.fill} stroke={st.stroke} />
                  <text x={x0 + si * bw + bw / 2} y={pad.t + ih - h - 4} textAnchor="middle" fontSize="10" fill="rgb(var(--heading))">{fmt(v, digits)}</text>
                </g>
              );
            })}
            <text x={pad.l + gi * gw + gw / 2} y={height - 8} textAnchor="middle" fontSize="11" fill="rgb(var(--ink))">{g}</text>
          </g>
        );
      })}
    </svg>
  );
}

/** Line chart for Recall@K: series = [{ key, values }] with values for K = 1..n */
export function LineChart({ series, height = 220, xLabel = "K", yLabel = "Recall@K" }) {
  const n = Math.max(...series.map((s) => s.values.length));
  const max = Math.max(0.05, ...series.flatMap((s) => s.values)) * 1.1;
  const w = 520, pad = { l: 40, r: 12, t: 12, b: 32 }, iw = w - pad.l - pad.r, ih = height - pad.t - pad.b;
  const x = (i) => pad.l + (i / (n - 1)) * iw, y = (v) => pad.t + ih - (v / max) * ih;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => t * max);
  return (
    <svg viewBox={`0 0 ${w} ${height}`} width="100%" role="img" aria-label={`${yLabel} for K = 1 to ${n}`}>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={w - pad.r} y1={y(t)} y2={y(t)} stroke="rgb(var(--line))" />
          <text x={pad.l - 6} y={y(t) + 4} textAnchor="end" fontSize="10" fill="rgb(var(--muted))">{t.toFixed(2)}</text>
        </g>
      ))}
      {[1, 5, 10, 15, 20].filter((k) => k <= n).map((k) => (
        <text key={k} x={x(k - 1)} y={height - 14} textAnchor="middle" fontSize="10" fill="rgb(var(--muted))">{k}</text>
      ))}
      <text x={w - pad.r} y={height - 2} textAnchor="end" fontSize="10" fill="rgb(var(--muted))">{xLabel}</text>
      <line x1={x(9)} x2={x(9)} y1={pad.t} y2={pad.t + ih} stroke="rgb(var(--accent-line))" strokeDasharray="3 3" />
      {series.map((s) => {
        const st = SERIES[s.key] || SERIES.sky;
        return (
          <g key={s.key}>
            <polyline fill="none" stroke={st.stroke} strokeWidth="2.5" points={s.values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
            <circle cx={x(9)} cy={y(s.values[9])} r="4" fill={st.stroke} />
          </g>
        );
      })}
    </svg>
  );
}

/** Scatter map of words: points = [{ word, x, y, group }] with x, y in 0..1 */
export function WordMap({ points, colors, onPick, height = 420 }) {
  const [hover, setHover] = useState(null);
  const w = 640, pad = 18;
  const px = (v) => pad + v * (w - 2 * pad), py = (v) => pad + (1 - v) * (height - 2 * pad);
  return (
    <svg viewBox={`0 0 ${w} ${height}`} width="100%" role="img" aria-label="2-D map of word vectors">
      <rect width={w} height={height} rx="10" fill="rgb(var(--surface))" />
      {points.map((p) => {
        const c = colors[p.group];
        const big = hover === p.word;
        return (
          <g key={p.word} onMouseEnter={() => setHover(p.word)} onMouseLeave={() => setHover(null)}
            onClick={() => onPick?.(p.word)} style={{ cursor: "pointer" }}>
            <circle cx={px(p.x)} cy={py(p.y)} r={big ? 7 : 5} fill={c.fill} stroke={c.stroke} strokeWidth="1.2" />
            {big && (
              <text x={px(p.x) + 9} y={py(p.y) + 4} fontSize="13" fontWeight="600" fill="rgb(var(--heading))"
                stroke="rgb(var(--surface))" strokeWidth="3" paintOrder="stroke">{p.word}</text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
