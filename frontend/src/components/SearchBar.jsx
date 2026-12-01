import { useEffect, useRef, useState } from "react";
import { suggest } from "../api/client.js";

/** Search input with vocabulary autocomplete for the last word typed. */
export default function SearchBar({ initial = "", onSubmit, size = "lg", autoFocus = false }) {
  const [value, setValue] = useState(initial);
  const [options, setOptions] = useState([]);
  const [active, setActive] = useState(-1);
  const timer = useRef();
  const typed = useRef(false); // only suggest after the user types, not for a prefilled query

  useEffect(() => setValue(initial), [initial]);

  useEffect(() => {
    clearTimeout(timer.current);
    const last = value.split(/\s+/).pop();
    if (!typed.current || !last || last.length < 2) { setOptions([]); return; }
    timer.current = setTimeout(() => {
      suggest(last).then((words) => setOptions(words.filter((w) => w !== last))).catch(() => setOptions([]));
    }, 200);
    return () => clearTimeout(timer.current);
  }, [value]);

  const pick = (word) => {
    const parts = value.split(/\s+/);
    parts[parts.length - 1] = word;
    setValue(parts.join(" ") + " ");
    setOptions([]);
  };

  const submit = (e) => {
    e.preventDefault();
    typed.current = false;
    setOptions([]);
    if (value.trim()) onSubmit(value.trim());
  };

  const onKey = (e) => {
    if (!options.length) return;
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => (a + 1) % options.length); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => (a - 1 + options.length) % options.length); }
    else if (e.key === "Tab" && active >= 0) { e.preventDefault(); pick(options[active]); }
    else if (e.key === "Escape") setOptions([]);
  };

  const big = size === "lg";
  return (
    <form onSubmit={submit} className="relative" role="search">
      <div className={`flex items-center gap-3 rounded-full border-2 border-accent-line bg-surface shadow-card transition focus-within:border-primary focus-within:ring-4 focus-within:ring-accent/30 ${big ? "px-5 py-3" : "px-4 py-1.5"}`}>
        <svg viewBox="0 0 20 20" className="h-5 w-5 shrink-0 text-muted" aria-hidden="true">
          <circle cx="9" cy="9" r="6" fill="none" stroke="currentColor" strokeWidth="2" />
          <path d="M14 14l4 4" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        </svg>
        <input id="search-input" value={value} onChange={(e) => { typed.current = true; setValue(e.target.value); setActive(-1); }} onKeyDown={onKey}
          autoFocus={autoFocus} autoComplete="off" placeholder="Describe what you need, e.g. quiet dishwasher for a small apartment"
          aria-label="Search products" className={`min-w-0 flex-1 bg-transparent outline-none placeholder:text-muted ${big ? "text-lg" : "text-sm"}`} />
        <button type="submit" className={`btn btn-primary rounded-full ${big ? "" : "py-1"}`}>Search</button>
      </div>
      {options.length > 0 && (
        <ul className="absolute left-6 right-6 top-full z-10 mt-1 overflow-hidden rounded-lg border border-accent-line bg-surface shadow-card" role="listbox">
          {options.map((w, i) => (
            <li key={w} role="option" aria-selected={i === active}>
              <button type="button" onMouseDown={(e) => { e.preventDefault(); pick(w); }}
                className={`block w-full px-4 py-1.5 text-left text-sm ${i === active ? "bg-primary-soft text-heading" : "hover:bg-sunk"}`}>{w}</button>
            </li>
          ))}
        </ul>
      )}
    </form>
  );
}
