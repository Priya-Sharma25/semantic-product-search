import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { errorMessage } from "../api/client.js";
import { Logo } from "../components/Layout.jsx";
import { useAuth } from "../context/AuthContext.jsx";

export default function Login() {
  const { signIn, signUp, user, signOut } = useAuth();
  const nav = useNavigate();
  const location = useLocation();
  const [mode, setMode] = useState("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const goBack = () => nav(location.state?.from || "/", { replace: true });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      if (mode === "signin") await signIn(email, password);
      else await signUp(email, password, name);
      goBack();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  if (user) {
    return (
      <div className="mx-auto max-w-md px-4 py-16">
        <div className="card p-6 text-center">
          <p>You're signed in as <b>{user.email}</b>{user.role === "analyst" && " (analyst)"}.</p>
          <div className="mt-4 flex justify-center gap-2">
            <Link to="/" className="btn btn-primary">Go to search</Link>
            <button className="btn" onClick={signOut}>Sign out</button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto grid max-w-4xl gap-0 px-4 py-12 md:grid-cols-2">
      <section className="flex flex-col justify-center gap-4 rounded-t-xl bg-band p-8 md:rounded-l-xl md:rounded-tr-none">
        <div className="flex items-center gap-2 font-display text-xl font-bold text-heading"><Logo className="h-7 w-7" /> ReviewLens</div>
        <h1 className="text-2xl font-bold">Find products by what people say about them.</h1>
        <p className="text-sm text-muted">Sign in to keep your search history and save products. Searching works without an account.</p>
        <ul className="space-y-1 text-sm text-heading">
          <li>✓ Search history you can re-run</li>
          <li>✓ Saved products in one place</li>
          <li>✓ Analyst accounts can re-run the evaluation</li>
        </ul>
      </section>
      <section className="card rounded-t-none p-8 md:rounded-l-none md:rounded-tr-xl">
        <div className="seg mb-6" role="group" aria-label="Choose sign in or create account">
          <button type="button" aria-pressed={mode === "signin"} onClick={() => { setMode("signin"); setError(null); }}>Sign in</button>
          <button type="button" aria-pressed={mode === "signup"} onClick={() => { setMode("signup"); setError(null); }}>Create account</button>
        </div>
        <form onSubmit={submit} className="space-y-4">
          {mode === "signup" && (
            <label className="block text-sm">
              <span className="eyebrow">Name (optional)</span>
              <input id="name" className="field mt-1 w-full" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />
            </label>
          )}
          <label className="block text-sm">
            <span className="eyebrow">Email</span>
            <input id="email" type="email" required className="field mt-1 w-full" value={email}
              onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
          </label>
          <label className="block text-sm">
            <span className="eyebrow">Password</span>
            <input id="password" type="password" required minLength={mode === "signup" ? 8 : undefined} className="field mt-1 w-full"
              value={password} onChange={(e) => setPassword(e.target.value)}
              autoComplete={mode === "signin" ? "current-password" : "new-password"} />
            {mode === "signup" && <span className="mt-1 block text-xs text-muted">At least 8 characters.</span>}
          </label>
          {error && <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800" role="alert">{error}</p>}
          <button className="btn btn-primary w-full" disabled={busy}>{busy ? "Please wait…" : mode === "signin" ? "Sign in" : "Create account"}</button>
        </form>
        <p className="mt-6 text-xs text-muted">Demo accounts: shopper@reviewlens.demo and analyst@reviewlens.demo.</p>
        <button className="btn mt-4 w-full" onClick={goBack}>Continue as guest</button>
      </section>
    </div>
  );
}
