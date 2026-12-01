import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-xl px-4 py-24 text-center">
      <p className="eyebrow">404</p>
      <h1 className="mt-2 text-3xl font-bold">Page not found</h1>
      <p className="mt-3 text-muted">That address doesn't match any page in ReviewLens.</p>
      <Link to="/" className="btn btn-primary mt-8">Back to search</Link>
    </div>
  );
}
