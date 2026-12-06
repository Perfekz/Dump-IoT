import { apiImage, apiRequest } from "./api";

const MACHINE_LINK_PATTERN = /^dumpiot:\/\/machine\/([A-Za-z0-9][A-Za-z0-9._-]{0,63})\/?$/i;

export function parseMachineDeepLink(value) {
  const match = MACHINE_LINK_PATTERN.exec(value.trim());
  return match ? match[1] : null;
}

function anonymousMachineSessionPath(anonymousSession, suffix = "") {
  return anonymousSession
    ? `/anonymous-sessions/${anonymousSession.id_sesion_anonima}/machine-sessions${suffix}`
    : `/machine-sessions${suffix}`;
}

export function getCurrentMachineSession(token, anonymousSession) {
  return apiRequest(anonymousMachineSessionPath(anonymousSession, "/current"), {
    token,
    anonymousToken: anonymousSession?.access_token,
  });
}

export function getAnonymousMachineSessionSummary(anonymousSession) {
  return apiRequest(
    anonymousMachineSessionPath(
      anonymousSession,
      `/current/summary`,
    ),
    { anonymousToken: anonymousSession?.access_token },
  );
}

export function startMachineSession(token, machineId, anonymousSession) {
  return apiRequest(anonymousMachineSessionPath(anonymousSession), {
    token,
    anonymousToken: anonymousSession?.access_token,
    method: "POST",
    body: { machine_id: machineId },
  });
}

export function finishMachineSession(token, sessionId, reason, anonymousSession) {
  const path = anonymousSession
    ? anonymousMachineSessionPath(anonymousSession, `/${sessionId}/finish`)
    : `/machine-sessions/${sessionId}/finish`;
  return apiRequest(path, {
    token,
    anonymousToken: anonymousSession?.access_token,
    method: "POST",
    body: { motivo: reason },
  });
}

export function getCurrentPendingObject(token, anonymousSession) {
  const path = anonymousSession
    ? anonymousMachineSessionPath(anonymousSession, "/current/pending-object")
    : "/machine-sessions/current/pending-object";
  return apiRequest(path, { token, anonymousToken: anonymousSession?.access_token });
}

export function getPendingObjectImage(token, pendingId, anonymousSession) {
  const path = anonymousSession
    ? anonymousMachineSessionPath(
      anonymousSession,
      `/current/pending-object/${pendingId}/image`,
    )
    : `/machine-sessions/current/pending-object/${pendingId}/image`;
  return apiImage(path, token, anonymousSession?.access_token);
}

export function reviewPendingObject(token, pendingId, material, anonymousSession) {
  const path = anonymousSession
    ? anonymousMachineSessionPath(
      anonymousSession,
      `/current/pending-object/${pendingId}/review`,
    )
    : `/machine-sessions/current/pending-object/${pendingId}/review`;
  return apiRequest(path, {
    token,
    anonymousToken: anonymousSession?.access_token,
    method: "POST",
    body: { material_confirmado: material },
  });
}
