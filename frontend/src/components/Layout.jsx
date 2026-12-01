import { Link, NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";

export function Logo({ className = "" }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <circle cx="14" cy="14" r="7.5" fill="none" stroke="currentColor" strokeWidth="3" />
      <circle cx="14" cy="14" r="3" fill="rgb(var(--accent))" />
      <path d="M19.5 19.5l6 6" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

const NAV = [
  ["/", "Search"],
  ["/compare", "Compare"],
  ["/dashboard", "Dashboard"],
  ["/explore", "Explorer"],
  ["/me", "History"],
  ["/about", "About"],
];

export default function Layout() {
  const { user, signOut } = useAuth();
  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-20 border-b border-accent-line bg-band">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <Link to="/" className="flex items-center gap-2 font-display text-lg font-bold text-heading">
            <Logo className="h-6 w-6 text-heading" /> ReviewLens
          </Link>
          <nav className="order-last -mx-1 flex w-full gap-1 overflow-x-auto text-sm [scrollbar-width:none] md:order-none md:mx-0 md:w-auto" aria-label="Main">
            {NAV.map(([to, label]) => (
              <NavLink key={to} to={to} end={to === "/"}
                className={({ isActive }) =>
                  `whitespace-nowrap rounded-lg px-3 py-1.5 transition ${isActive ? "bg-surface font-semibold text-heading shadow-sm" : "text-heading/75 hover:bg-surface/60 hover:text-heading"}`}>
                {label}
              </NavLink>
            ))}
          </nav>
          {user ? (
            <div className="ml-auto flex items-center gap-2 text-sm">
              <Link to="/me" className="hidden items-center gap-2 text-heading sm:flex" title={user.email}>
                <span className="grid h-7 w-7 place-items-center rounded-full bg-surface font-semibold">{(user.name || user.email)[0].toUpperCase()}</span>
                <span className="max-w-[10rem] truncate">{user.name || user.email}</span>
                {user.role === "analyst" && <span className="chip bg-surface">analyst</span>}
              </Link>
              <button className="btn whitespace-nowrap" onClick={signOut}>Sign out</button>
            </div>
          ) : (
            <Link to="/login" className="btn btn-primary ml-auto whitespace-nowrap">Sign in</Link>
          )}
        </div>
      </header>
      <main className="flex-1">
        <Outlet />
      </main>
      <footer className="border-t border-line py-6 text-center text-xs text-muted">
        ReviewLens · Word2Vec semantic search over Amazon Reviews 2023 (All Beauty, Appliances, Video Games) ·{" "}
        <Link to="/about" className="underline hover:text-heading">How it works</Link>
      </footer>
    </div>
  );
}
