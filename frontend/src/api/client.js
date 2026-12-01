import axios from "axios";

// VITE_API_URL is set for deployed builds (e.g. https://reviewlens-api.onrender.com).
// In development it is empty and Vite proxies /api to the local FastAPI server.
export const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || "", timeout: 20000 });

// The signed-in user's token is attached to every request (set by AuthContext).
let authToken = null;
export function setAuthToken(token) {
  authToken = token;
}
api.interceptors.request.use((config) => {
  if (authToken) config.headers.Authorization = `Bearer ${authToken}`;
  return config;
});

export function errorMessage(err) {
  const d = err?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d[0]?.msg) return d[0].msg.replace(/^Value error, /, "");
  if (err?.response) return "The request was not valid. Check what you entered.";
  if (err?.code === "ECONNABORTED") return "The server took too long to answer. Try again.";
  return "Can't reach the ReviewLens API. Start the backend (make dev-backend) and try again.";
}

export const CATEGORY_OPTIONS = [
  { id: "", label: "All categories" },
  { id: "All_Beauty", label: "All Beauty" },
  { id: "Appliances", label: "Appliances" },
  { id: "Video_Games", label: "Video Games" },
];

const data = (r) => r.data;

// search
export const getStats = () => api.get("/api/stats").then(data);
export const search = (params) => api.get("/api/search", { params }).then(data);
export const suggest = (prefix) => api.get("/api/suggest", { params: { prefix } }).then(data);
export const getProduct = (asin, q) => api.get(`/api/products/${encodeURIComponent(asin)}`, { params: q ? { q } : {} }).then(data);
export const getSimilar = (asin, k = 8) => api.get(`/api/products/${encodeURIComponent(asin)}/similar`, { params: { k } }).then(data);

// accounts
export const register = (body) => api.post("/api/auth/register", body).then(data);
export const login = (body) => api.post("/api/auth/login", body).then(data);
export const getMe = () => api.get("/api/auth/me").then(data);
export const getHistory = () => api.get("/api/me/history").then(data);
export const deleteHistoryItem = (id) => api.delete(`/api/me/history/${id}`);
export const clearHistory = () => api.delete("/api/me/history");
export const getSaved = () => api.get("/api/me/saved").then(data);
export const getSavedIds = () => api.get("/api/me/saved/ids").then(data);
export const saveProduct = (asin) => api.post(`/api/me/saved/${encodeURIComponent(asin)}`);
export const unsaveProduct = (asin) => api.delete(`/api/me/saved/${encodeURIComponent(asin)}`);

// compare, evaluation, explorer
export const compare = (q, k = 10) => api.get("/api/compare", { params: { q, k } }).then(data);
export const getEvalSummary = () => api.get("/api/eval/summary").then(data);
export const getEvalQueries = () => api.get("/api/eval/queries").then(data);
export const runEval = () => api.post("/api/eval/run", null, { timeout: 120000 }).then(data);
export const getNeighbours = (word, k = 10) => api.get("/api/embeddings/neighbors", { params: { word, k } }).then(data);
export const getAnalogy = (positive, negative) =>
  api.get("/api/embeddings/analogy", { params: { positive, negative }, paramsSerializer: { indexes: null } }).then(data);
export const getProjection = () => api.get("/api/embeddings/projection", { timeout: 60000 }).then(data);
export const getEmbeddingInfo = () => api.get("/api/embeddings/info").then(data);
