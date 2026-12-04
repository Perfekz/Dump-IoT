const SERVER_URL = (process.env.EXPO_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");
const API_BASE_URL = `${SERVER_URL}/api/v1`;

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

export async function apiRequest(path, { token, method = "GET", body, query } = {}) {
  const search = new URLSearchParams();
  Object.entries(query || {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  });
  const queryString = search.toString();
  const url = `${apiUrl(path)}${queryString ? `?${queryString}` : ""}`;
  const headers = { Accept: "application/json" };

  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const response = await fetch(url, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const payload = response.status === 204 ? null : await response.json().catch(() => null);

  if (!response.ok) throw new ApiError(errorMessage(payload?.detail, response.status), response.status);
  return payload;
}

export async function apiImage(path, token) {
  const headers = { Accept: "image/jpeg, image/png" };
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(apiUrl(path), { headers });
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
  const response = await fetch(`${API_BASE_URL}/auth/token`, {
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
