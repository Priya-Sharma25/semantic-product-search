const escape = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Split text into [{text, hit}] parts, marking whole-word, case-insensitive matches of `words`. */
export function highlightParts(text, words) {
  if (!text) return [];
  const list = [...new Set((words || []).filter(Boolean).map((w) => w.toLowerCase()))].sort((a, b) => b.length - a.length);
  if (!list.length) return [{ text, hit: false }];
  const re = new RegExp(`(?<![\\w'])(${list.map(escape).join("|")})(?![\\w'])`, "gi");
  const parts = [];
  let last = 0;
  for (const m of text.matchAll(re)) {
    if (m.index > last) parts.push({ text: text.slice(last, m.index), hit: false });
    parts.push({ text: m[0], hit: true });
    last = m.index + m[0].length;
  }
  if (last < text.length) parts.push({ text: text.slice(last), hit: false });
  return parts;
}
