import axios from "axios";
import { getCsrfToken } from "./csrf";

// Empty by default: the SPA and API share an origin (nginx or the Vite dev proxy forward /api), which
// is what makes SameSite=Lax session cookies work. Set VITE_API_BASE_URL only for a same-site API host.
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const REQUEST_BASE_URL = import.meta.env.DEV ? "" : API_BASE_URL;

const SAFE_METHODS = new Set(["get", "head", "options"]);
const AUTH_PATH = "/api/v1/auth/";

const apiClient = axios.create({
  baseURL: REQUEST_BASE_URL,
  headers: { "Content-Type": "application/json" },
  timeout: 30000,
  withCredentials: true,
});

let unauthorizedHandler = null;

// AuthContext registers a handler so a 401 navigates inside the SPA (preserving the return URL).
export const setUnauthorizedHandler = (handler) => {
  unauthorizedHandler = handler;
};

apiClient.interceptors.request.use((config) => {
  const method = (config.method || "get").toLowerCase();
  const csrfToken = getCsrfToken();
  if (!SAFE_METHODS.has(method) && csrfToken) {
    config.headers["X-CSRF-Token"] = csrfToken;
  }
  return config;
});

export const toApiError = (error) => {
  const data = error?.response?.data;
  const envelope = data?.error;
  const detail = data?.detail;
  let message;
  if (envelope?.message) {
    message = envelope.message;
    if (envelope.code === "validation_error" && Array.isArray(envelope.details) && envelope.details.length) {
      message =
        envelope.details
          .map((item) => item.msg || item.message)
          .filter(Boolean)
          .join(", ") || message;
    }
  } else if (typeof detail === "string") {
    message = detail;
  } else if (Array.isArray(detail)) {
    message = detail.map((item) => item.msg || JSON.stringify(item)).join(", ");
  } else {
    message = data?.message || error?.message || "API request failed";
  }
  return {
    status: error?.response?.status,
    code: envelope?.code,
    requestId: envelope?.request_id,
    retryAfter: Number(error?.response?.headers?.["retry-after"]) || undefined,
    message,
    data,
    raw: error,
  };
};

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const url = error?.config?.url || "";
    // 401s from the auth endpoints themselves (bad password, "not signed in yet" on boot) are expected.
    if (error?.response?.status === 401 && !url.includes(AUTH_PATH) && unauthorizedHandler) {
      unauthorizedHandler();
    }
    return Promise.reject(toApiError(error));
  },
);

export default apiClient;
export { API_BASE_URL };
