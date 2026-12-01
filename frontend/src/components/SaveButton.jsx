import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { errorMessage } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";

/** Save / unsave a product. Guests are sent to sign in. */
export default function SaveButton({ asin, compact = false }) {
  const { user, savedIds, toggleSaved } = useAuth();
  const nav = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const saved = savedIds.has(asin);

  const onClick = async () => {
    if (!user) { nav("/login", { state: { from: window.location.pathname + window.location.search } }); return; }
    setBusy(true); setError(null);
    try { await toggleSaved(asin); } catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  };

  return (
    <span className="inline-flex items-center gap-2">
      <button type="button" onClick={onClick} disabled={busy} aria-pressed={saved}
        className={`btn ${saved ? "btn-primary" : ""} ${compact ? "px-2 py-0.5 text-xs" : ""}`}
        title={user ? (saved ? "Remove from saved" : "Save this product") : "Sign in to save products"}>
        {saved ? "★ Saved" : "☆ Save"}
      </button>
      {error && <span className="text-xs text-red-700">{error}</span>}
    </span>
  );
}
