import axios from "axios";

const RAW_BASE = (import.meta.env.VITE_API_BASE_URL || "/api").trim().replace(/\/+$/, "");
const API_BASE = RAW_BASE.endsWith("/api") ? RAW_BASE : `${RAW_BASE}/api`;

export function resolveApiUrl(path) {
  if (!path) return "";
  if (/^https?:\/\//i.test(path)) return path;
  if (path.startsWith("/api/")) return `${API_BASE}${path.slice(4)}`;
  if (path.startsWith("/")) return `${API_BASE}${path}`;
  return `${API_BASE}/${path}`;
}

const api = axios.create({
  baseURL: API_BASE,
  timeout: 25000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("civicledger_access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry) {
      const refreshToken = localStorage.getItem("civicledger_refresh_token");
      if (refreshToken && !original.url?.includes("/auth/login")) {
        original._retry = true;
        try {
          const res = await axios.post(
            `${API_BASE}/auth/refresh`,
            {},
            { headers: { Authorization: `Bearer ${refreshToken}` } }
          );
          const newAccess = res.data.access_token;
          localStorage.setItem("civicledger_access_token", newAccess);
          original.headers.Authorization = `Bearer ${newAccess}`;
          return api(original);
        } catch {
          localStorage.removeItem("civicledger_access_token");
          localStorage.removeItem("civicledger_refresh_token");
        }
      }
    }
    return Promise.reject(error);
  }
);

export const authAPI = {
  register: (payload) => api.post("/v1/auth/register", payload),
  login: (payload) => api.post("/v1/auth/login", payload),
  logout: () => api.post("/v1/auth/logout"),
  forgotPassword: (email) => api.post("/v1/auth/forgot-password", { email }),
  me: () => api.get("/auth/me"),
  updateProfile: (payload) => api.patch("/auth/profile", payload),
  notifications: () => api.get("/auth/notifications"),
  markRead: (id) => api.patch(`/auth/notifications/${id}/read`),
  markAllRead: () => api.post("/auth/notifications/read-all"),
};

export const complaintsAPI = {
  list: (params) => api.get("/complaints", { params }),
  departments: () => api.get("/complaints/departments"),
  categories: () => api.get("/complaints/categories"),
  get: (identifier) => api.get(`/complaints/${encodeURIComponent(identifier)}`),
  receiptUrl: (id) => `${API_BASE}/complaints/${id}/receipt.pdf`,
  resolveUrl: (path) => resolveApiUrl(path),
  create: (formData) =>
    api.post("/complaints", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  upvote: (id) => api.post(`/complaints/${id}/upvote`),
  feedback: (id, payload) => api.post(`/complaints/${id}/feedback`, payload),
  reopen: (id, reason) => api.post(`/complaints/${id}/reopen`, { reason }),
  respondAssignment: (id, payload) => api.post(`/complaints/${id}/assignment-response`, payload),
  requestEscalation: (id, payload) => api.post(`/complaints/${id}/request-escalation`, payload),
  updateStatus: (id, formData) =>
    api.patch(`/complaints/${id}/status`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  escalate: (id, reason) => api.post(`/complaints/${id}/escalate`, { reason }),
  verify: (id) => api.post(`/complaints/${id}/verify`),
};

export const aiAPI = {
  analyze: (payload) => api.post("/ai/analyze", payload),
  metrics: () => api.get("/ai/metrics"),
  retrain: () => api.post("/ai/retrain"),
};

export const analyticsAPI = {
  overview: (params) => api.get("/analytics/overview", { params }),
  v1AdminAnalytics: (params) => api.get("/v1/admin/analytics", { params }),
  downloadReportPdf: (params) =>
    api.get("/v1/admin/analytics/report.pdf", { params, responseType: "blob" }),
};

export const v1PublicAPI = {
  track: (code) => api.get(`/v1/public/track/${encodeURIComponent(code)}`),
  verify: (code) => api.get(`/v1/public/verify/${encodeURIComponent(code)}`),
  qrUrl: (code) => `${API_BASE}/v1/public/qr/${encodeURIComponent(code)}.svg`,
};

export const blockchainAPI = {
  status: () => api.get("/blockchain/status"),
  transactions: (limit = 25) => api.get("/blockchain/transactions", { params: { limit } }),
  verifyByCode: (code) => api.get(`/blockchain/verify/${encodeURIComponent(code)}`),
  outbox: () => api.get("/blockchain/outbox"),
  retryOutbox: (id) => api.post(`/blockchain/outbox/${id}/retry`),
  retryAllOutbox: () => api.post("/blockchain/outbox/retry-all"),
};

export const geoAPI = {
  search: (q) => api.get("/geo/search", { params: { q } }),
};

export const adminAPI = {
  departments: () => api.get("/admin/departments"),
  createDepartment: (payload) => api.post("/admin/departments", payload),
  updateDepartment: (id, payload) => api.patch(`/admin/departments/${id}`, payload),
  categories: () => api.get("/admin/categories"),
  createCategory: (payload) => api.post("/admin/categories", payload),
  toggleCategory: (id, payload) => api.patch(`/admin/categories/${id}`, payload),
  users: (role) => api.get("/admin/users", { params: role ? { role } : {} }),
  createUser: (payload) => api.post("/admin/users", payload),
  updateUser: (id, payload) => api.patch(`/admin/users/${id}`, payload),
  assignComplaint: (id, payload) => api.post(`/admin/complaints/${id}/assign`, payload),
  settings: () => api.get("/admin/settings"),
  updateSettings: (settingsObj) => api.patch("/admin/settings", { settings: settingsObj }),
  auditLogs: (limit = 50) => api.get("/admin/audit-logs", { params: { limit } }),
  escalations: () => api.get("/admin/escalations"),
  runSlaSweep: () => api.post("/admin/sla-sweep"),
};

export const systemAPI = {
  health: () => api.get("/health"),
  integrations: () => api.get("/system/integrations"),
  docsUrl: () => `${API_BASE}/docs/`,
};

export default api;
