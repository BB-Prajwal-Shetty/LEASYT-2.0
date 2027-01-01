const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000/api/v1";
export const AUTH_TOKEN_KEY = "leasyt_access_token";

const STORAGE_NAMES = ["localStorage", "sessionStorage"];

export function readStoredAuthToken(key = AUTH_TOKEN_KEY) {
  for (const storageName of STORAGE_NAMES) {
    try {
      const storage = globalThis?.[storageName];
      if (!storage || typeof storage.getItem !== "function") {
        continue;
      }
      const token = storage.getItem(key);
      if (typeof token === "string" && token.trim()) {
        return token.trim();
      }
    } catch {
      continue;
    }
  }
  return null;
}

export function clearStoredAuthToken(key = AUTH_TOKEN_KEY) {
  for (const storageName of STORAGE_NAMES) {
    try {
      const storage = globalThis?.[storageName];
      if (!storage || typeof storage.removeItem !== "function") {
        continue;
      }
      storage.removeItem(key);
    } catch {
      continue;
    }
  }
}

export function saveStoredAuthToken(
  token,
  rememberMe = false,
  key = AUTH_TOKEN_KEY
) {
  clearStoredAuthToken(key);
  const cleanToken = typeof token === "string" ? token.trim() : "";
  if (!cleanToken) {
    return false;
  }

  const targetStorages = rememberMe
    ? ["localStorage", "sessionStorage"]
    : ["sessionStorage"];

  for (const storageName of targetStorages) {
    try {
      const storage = globalThis?.[storageName];
      if (!storage || typeof storage.setItem !== "function") {
        continue;
      }
      storage.setItem(key, cleanToken);
      return true;
    } catch {
      continue;
    }
  }

  return false;
}

function resolveApiBaseUrl() {
  const configured = import.meta.env?.VITE_API_BASE_URL;
  if (typeof configured !== "string") {
    return DEFAULT_API_BASE_URL;
  }

  const normalized = configured.trim().replace(/\/+$/, "");
  return normalized || DEFAULT_API_BASE_URL;
}

export const API_BASE_URL = resolveApiBaseUrl();

function buildRequestUrl(path) {
  if (typeof path !== "string") {
    throw new TypeError("API request path must be a string.");
  }

  const trimmedPath = path.trim();
  if (!trimmedPath) {
    return API_BASE_URL;
  }
  if (/^https?:\/\//i.test(trimmedPath)) {
    throw new TypeError("External URLs are not allowed in LEASYT API requests.");
  }

  const normalizedPath = trimmedPath.startsWith("/")
    ? trimmedPath
    : `/${trimmedPath}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

function normalizeHeaders(customHeaders) {
  if (!customHeaders) {
    return {};
  }

  if (customHeaders instanceof Headers) {
    return Object.fromEntries(customHeaders.entries());
  }

  return { ...customHeaders };
}

function hasHeaderIgnoreCase(headers, targetName) {
  const lowerTarget = targetName.toLowerCase();
  return Object.keys(headers).some((key) => key.toLowerCase() === lowerTarget);
}

function isRawBodyType(body) {
  return (
    (typeof FormData !== "undefined" && body instanceof FormData) ||
    (typeof URLSearchParams !== "undefined" && body instanceof URLSearchParams) ||
    (typeof Blob !== "undefined" && body instanceof Blob)
  );
}

function formatErrorDetail(detail, fallbackMessage) {
  if (typeof detail === "string" && detail.trim()) {
    return detail.trim();
  }

  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map((entry) => {
        if (typeof entry === "string") {
          return entry.trim();
        }
        if (entry && typeof entry === "object") {
          const msg =
            typeof entry.msg === "string" && entry.msg.trim()
              ? entry.msg.trim()
              : null;
          const locParts = Array.isArray(entry.loc)
            ? entry.loc.filter(
                (part) =>
                  part !== "body" && part !== "query" && part !== "path"
              )
            : [];
          const fieldPath = locParts.join(".");

          if (msg && fieldPath) {
            return `${fieldPath}: ${msg}`;
          }
          if (msg) {
            return msg;
          }
        }
        return null;
      })
      .filter(Boolean);

    if (messages.length > 0) {
      return messages.join("; ");
    }
  }

  if (detail && typeof detail === "object") {
    if (typeof detail.message === "string" && detail.message.trim()) {
      return detail.message.trim();
    }
  }

  return fallbackMessage;
}

async function parseResponseBody(response) {
  if (response.status === 204 || response.status === 205) {
    return null;
  }

  const rawText = await response.text();
  if (!rawText || !rawText.trim()) {
    return null;
  }

  try {
    return JSON.parse(rawText);
  } catch {
    return rawText;
  }
}

export async function apiRequest(path, options = {}) {
  const {
    method = "GET",
    body,
    headers: customHeaders,
    token,
    signal,
  } = options;

  const url = buildRequestUrl(path);
  const headers = normalizeHeaders(customHeaders);

  if (!hasHeaderIgnoreCase(headers, "accept")) {
    headers.Accept = "application/json";
  }

  if (typeof token === "string" && token.trim()) {
    if (!hasHeaderIgnoreCase(headers, "authorization")) {
      headers.Authorization = `Bearer ${token.trim()}`;
    }
  }

  const fetchOptions = {
    method: typeof method === "string" ? method.toUpperCase() : "GET",
    headers,
  };

  if (signal) {
    fetchOptions.signal = signal;
  }

  if (body !== undefined && body !== null) {
    if (isRawBodyType(body)) {
      fetchOptions.body = body;
    } else if (typeof body === "string") {
      if (!hasHeaderIgnoreCase(headers, "content-type")) {
        headers["Content-Type"] = "application/json";
      }
      fetchOptions.body = body;
    } else {
      if (!hasHeaderIgnoreCase(headers, "content-type")) {
        headers["Content-Type"] = "application/json";
      }
      fetchOptions.body = JSON.stringify(body);
    }
  }

  let response;
  try {
    response = await fetch(url, fetchOptions);
  } catch (err) {
    if (err && typeof err === "object") {
      if (err.name !== "AbortError") {
        err.isNetworkError = true;
      }
      throw err;
    }
    const networkError = new Error(
      typeof err === "string" && err.trim()
        ? err.trim()
        : "Network request failed."
    );
    networkError.isNetworkError = true;
    throw networkError;
  }
  const data = await parseResponseBody(response);

  if (!response.ok) {
    const fallbackMessage = `Request failed with status ${response.status}${
      response.statusText ? ` ${response.statusText}` : ""
    }`;
    const detailMessage =
      data && typeof data === "object"
        ? formatErrorDetail(data.detail ?? data.message, fallbackMessage)
        : typeof data === "string" && data.trim()
          ? data.trim()
          : fallbackMessage;

    const error = new Error(detailMessage);
    error.status = response.status;
    error.data = data;
    error.detail = data && typeof data === "object" ? data.detail ?? null : null;
    throw error;
  }

  return data;
}

export default apiRequest;