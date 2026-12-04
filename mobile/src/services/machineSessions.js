import { apiImage, apiRequest } from "./api";

const MACHINE_LINK_PATTERN = /^dumpiot:\/\/machine\/([A-Za-z0-9][A-Za-z0-9._-]{0,63})\/?$/i;

export function parseMachineDeepLink(value) {
  const match = MACHINE_LINK_PATTERN.exec(value.trim());
  return match ? match[1] : null;
}

export function getCurrentMachineSession(token) {
  return apiRequest("/machine-sessions/current", { token });
}

export function startMachineSession(token, machineId) {
  return apiRequest("/machine-sessions", {
    token,
    method: "POST",
    body: { machine_id: machineId },
  });
}

export function finishMachineSession(token, sessionId, reason) {
  return apiRequest(`/machine-sessions/${sessionId}/finish`, {
    token,
    method: "POST",
    body: { motivo: reason },
  });
}

export function getCurrentPendingObject(token) {
  return apiRequest("/machine-sessions/current/pending-object", { token });
}

export function getPendingObjectImage(token, pendingId) {
  return apiImage(`/machine-sessions/current/pending-object/${pendingId}/image`, token);
}

export function reviewPendingObject(token, pendingId, material) {
  return apiRequest(`/machine-sessions/current/pending-object/${pendingId}/review`, {
    token,
    method: "POST",
    body: { material_confirmado: material },
  });
}
