const SERVER_URL = (process.env.EXPO_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");
const API_BASE_URL = `${SERVER_URL}/api/v1`;
const REQUEST_TIMEOUT_MS = 15000;
const CONNECTION_ERROR_MESSAGE =
  "No se pudo conectar con la API. En Expo Go, configura EXPO_PUBLIC_API_URL con la IPv4 de tu PC (no localhost) y verifica que el backend esté activo.";

export function apiUrl(path) {
  return `${API_BASE_URL}${path}`;
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function errorMessage(detail, status) {
  if (typeof detail === "string") return detail;
  if (typeof detail?.message === "string") return detail.message;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => item.msg).filter(Boolean);
    if (messages.length) return messages.join(", ");
  }
  return `La solicitud falló (${status}).`;
}

async function fetchApi(url, options) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (error) {
    if (controller.signal.aborted || error instanceof TypeError) {
      throw new ApiError(CONNECTION_ERROR_MESSAGE, 0);
    }
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

export async function apiRequest(path, {
  token,
  anonymousToken,
  method = "GET",
  body,
  query,
} = {}) {
  const search = new URLSearchParams();
  Object.entries(query || {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  });
  const queryString = search.toString();
  const url = `${apiUrl(path)}${queryString ? `?${queryString}` : ""}`;
  const headers = { Accept: "application/json" };

  if (token) headers.Authorization = `Bearer ${token}`;
  if (anonymousToken) headers["X-Anonymous-Session-Token"] = anonymousToken;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const response = await fetchApi(url, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const payload = response.status === 204 ? null : await response.json().catch(() => null);

  if (!response.ok) throw new ApiError(errorMessage(payload?.detail, response.status), response.status);
  return payload;
}

export async function apiImage(path, token, anonymousToken) {
  const headers = { Accept: "image/jpeg, image/png" };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (anonymousToken) headers["X-Anonymous-Session-Token"] = anonymousToken;

  const response = await fetchApi(apiUrl(path), { headers });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new ApiError(errorMessage(payload?.detail, response.status), response.status);
  }

  const image = await response.blob();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        resolve(reader.result);
      } else {
        reject(new Error("La respuesta de imagen no tiene un formato legible."));
      }
    };
    reader.onerror = () => reject(new Error("No se pudo leer la imagen recibida."));
    reader.readAsDataURL(image);
  });
}

export async function signIn(email, password) {
  const form = new URLSearchParams({ username: email, password });
  const response = await fetchApi(`${API_BASE_URL}/auth/token`, {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: form.toString(),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(errorMessage(payload?.detail, response.status), response.status);
  return payload;
}

export async function registerUser({ nombre, correo, contrasena }) {
  return apiRequest("/auth/register", {
    method: "POST",
    body: { nombre, correo, contrasena },
  });
}
