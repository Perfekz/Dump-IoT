const API_BASE_URL = "/api/v1";
const TOKEN_KEY = "dump-iot-admin-token";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function getAccessToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setAccessToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

function getErrorMessage(payload, status) {
  const detail = payload?.detail;
  if (typeof detail === "string") return detail;
  if (detail?.message) return detail.message;
  if (Array.isArray(detail?.errors) && detail.errors.length > 0) {
    return detail.errors.map((error) => error.message).join(" ");
  }
  return `La solicitud falló (${status}).`;
}

export async function apiRequest(path, { method = "GET", body, query } = {}) {
  const url = new URL(`${API_BASE_URL}${path}`, window.location.origin);
  if (query) {
    Object.entries(query).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    });
  }

  const headers = { Accept: "application/json" };
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const response = await fetch(url, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const payload = response.status === 204 ? null : await response.json().catch(() => null);

  if (!response.ok) {
    if (response.status === 401 && token) {
      setAccessToken(null);
      window.dispatchEvent(new Event("dump-iot:session-expired"));
    }
    throw new ApiError(getErrorMessage(payload, response.status), response.status);
  }

  return payload;
}

export async function login(correo, contrasena) {
  const form = new URLSearchParams({ username: correo, password: contrasena });
  const response = await fetch(`${API_BASE_URL}/auth/token`, {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: form,
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(getErrorMessage(payload, response.status), response.status);
  return payload.access_token;
}
