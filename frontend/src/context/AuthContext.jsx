import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import * as apiClient from "../api/client.js";

const AuthContext = createContext(null);
const STORAGE_KEY = "reviewlens.session";

function readSession() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) || null;
  } catch {
    return null;
  }
}

function writeSession(session) {
  try {
    if (session) localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
    else localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* storage unavailable (private mode): the session lasts until the tab closes */
  }
}

export function AuthProvider({ children }) {
  const [session, setSession] = useState(() => {
    const s = readSession();
    apiClient.setAuthToken(s?.token || null);
    return s;
  });
  const [savedIds, setSavedIds] = useState(() => new Set());

  const apply = useCallback((s) => {
    apiClient.setAuthToken(s?.token || null);
    writeSession(s);
    setSession(s);
  }, []);

  // Check a stored token once on load; drop it if it expired.
  useEffect(() => {
    if (!session?.token) return;
    apiClient.getMe().then((user) => apply({ ...session, user })).catch(() => apply(null));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!session?.token) { setSavedIds(new Set()); return; }
    apiClient.getSavedIds().then((ids) => setSavedIds(new Set(ids))).catch(() => setSavedIds(new Set()));
  }, [session?.token]);

  const value = useMemo(() => ({
    user: session?.user || null,
    signIn: async (email, password) => {
      const r = await apiClient.login({ email, password });
      apply({ token: r.access_token, user: r.user });
      return r.user;
    },
    signUp: async (email, password, name) => {
      const r = await apiClient.register({ email, password, name });
      apply({ token: r.access_token, user: r.user });
      return r.user;
    },
    signOut: () => apply(null),
    savedIds,
    toggleSaved: async (asin) => {
      const next = new Set(savedIds);
      if (savedIds.has(asin)) { await apiClient.unsaveProduct(asin); next.delete(asin); }
      else { await apiClient.saveProduct(asin); next.add(asin); }
      setSavedIds(next);
    },
  }), [session, savedIds, apply]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);
