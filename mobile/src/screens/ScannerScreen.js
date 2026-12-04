import React, { useCallback, useEffect, useState } from "react";
import { Image, Modal, StyleSheet, Text, View } from "react-native";
import { CameraView, useCameraPermissions } from "expo-camera";
import { AppButton, Card, LoadingState, Notice, Page, PageHeading } from "../components/Shared";
import { apiRequest } from "../services/api";
import {
  finishMachineSession,
  getCurrentMachineSession,
  getCurrentPendingObject,
  getPendingObjectImage,
  parseMachineDeepLink,
  reviewPendingObject,
  startMachineSession,
} from "../services/machineSessions";
import { colors } from "../theme";

const MATERIAL_OPTIONS = [
  { value: "BOTELLA_PLASTICA", label: "Botella plástica" },
  { value: "CARTON", label: "Cartón" },
  { value: "LATA", label: "Lata" },
  { value: "VIDRIO", label: "Vidrio" },
];

function formatExpiry(value) {
  return new Date(value).toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit" });
}

function hasRecentEmptyChamberReport(session) {
  if (session?.estado_camara !== "EMPTY" || !session.fecha_estado_camara) return false;
  const age = Date.now() - new Date(session.fecha_estado_camara).getTime();
  return age >= 0 && age <= 15000;
}

export default function ScannerScreen({
  token,
  initialMachineId,
  onMachineLinkHandled,
  onUserUpdated,
}) {
  const [permission, requestPermission] = useCameraPermissions();
  const [scannedValue, setScannedValue] = useState("");
  const [machineSession, setMachineSession] = useState(null);
  const [pendingObject, setPendingObject] = useState(null);
  const [pendingImageUri, setPendingImageUri] = useState(null);
  const [pendingImageLoading, setPendingImageLoading] = useState(false);
  const [availabilityAcknowledged, setAvailabilityAcknowledged] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    getCurrentMachineSession(token)
      .then((session) => { if (active) setMachineSession(session); })
      .catch((requestError) => { if (active) setError(requestError.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [token]);

  const reserveMachine = useCallback(async (machineId, qrValue) => {
    setScannedValue(qrValue);
    setError("");
    setNotice("");
    setSubmitting(true);
    try {
      const session = await startMachineSession(token, machineId);
      setMachineSession(session);
      setNotice("La sesión de máquina está activa. Finalízala al terminar.");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  }, [token]);

  useEffect(() => {
    if (!initialMachineId) return;
    reserveMachine(initialMachineId, `dumpiot://machine/${initialMachineId}`);
    onMachineLinkHandled();
  }, [initialMachineId, onMachineLinkHandled, reserveMachine]);

  useEffect(() => {
    setAvailabilityAcknowledged(false);
  }, [machineSession?.id_sesion_maquina, machineSession?.estado_camara]);

  useEffect(() => {
    if (machineSession?.estado !== "ACTIVE") return undefined;
    let active = true;
    const refreshMachineSession = async () => {
      try {
        const session = await getCurrentMachineSession(token);
        if (active) {
          setMachineSession(session);
          if (!session) setNotice("La sesión de máquina ya no está activa.");
        }
      } catch (requestError) {
        if (active) setError(requestError.message);
      }
    };
    const interval = setInterval(refreshMachineSession, 2000);
    return () => {
      active = false;
      clearInterval(interval);
    };
  }, [machineSession?.estado, machineSession?.id_sesion_maquina, token]);

  useEffect(() => {
    if (machineSession?.estado !== "ACTIVE") return undefined;
    const remaining = Math.max(0, new Date(machineSession.fecha_expiracion).getTime() - Date.now());
    const timeout = setTimeout(() => {
      getCurrentMachineSession(token)
        .then((session) => {
          setMachineSession(session);
          if (!session) setNotice("La sesión de máquina expiró.");
        })
        .catch((requestError) => setError(requestError.message));
    }, remaining + 500);
    return () => clearTimeout(timeout);
  }, [machineSession?.fecha_expiracion, token]);

  useEffect(() => {
    if (!pendingObject || pendingObject.status !== "PENDING") {
      setPendingImageUri(null);
      setPendingImageLoading(false);
      return undefined;
    }

    let active = true;
    setPendingImageUri(null);
    setPendingImageLoading(true);
    setError("");
    getPendingObjectImage(token, pendingObject.pending_id)
      .then((imageUri) => {
        if (active) setPendingImageUri(imageUri);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setPendingImageLoading(false);
      });
    return () => {
      active = false;
    };
  }, [pendingObject?.pending_id, pendingObject?.status, token]);

  useEffect(() => {
    if (machineSession?.estado !== "ACTIVE") {
      setPendingObject(null);
      return undefined;
    }
    let active = true;
    async function refreshPendingObject() {
      try {
        const pending = await getCurrentPendingObject(token);
        if (active) {
          setPendingObject((current) => {
            if (!pending) return null;
            if (
              current?.pending_id === pending.pending_id
              && current.status === pending.status
            ) {
              return current;
            }
            return pending;
          });
        }
      } catch (requestError) {
        if (active) setError(requestError.message);
      }
    }
    refreshPendingObject();
    const interval = setInterval(refreshPendingObject, 2000);
    return () => {
      active = false;
      clearInterval(interval);
    };
  }, [machineSession?.estado, machineSession?.id_sesion_maquina, token]);

  async function handleBarcode({ data }) {
    setScannedValue(data);
    const machineId = parseMachineDeepLink(data);
    if (!machineId) {
      setError("El QR no es válido. Debe identificar una máquina Dump-IoT.");
      return;
    }
    await reserveMachine(machineId, data);
  }

  async function closeSession() {
    setSubmitting(true);
    setError("");
    try {
      await finishMachineSession(
        token,
        machineSession.id_sesion_maquina,
        "Finalizada por el usuario desde la aplicación.",
      );
      setMachineSession(null);
      setPendingObject(null);
      setScannedValue("");
      const profile = await apiRequest("/users/me", { token });
      onUserUpdated(profile);
      setNotice(
        `Sesión finalizada. Saldo actualizado: ${profile.puntos_disponibles} puntos.`,
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  }

  function acknowledgeAvailability() {
    setAvailabilityAcknowledged(true);
  }

  async function confirmMaterial(material) {
    if (!pendingObject) return;
    setReviewing(true);
    setError("");
    try {
      const result = await reviewPendingObject(token, pendingObject.pending_id, material);
      setPendingObject((current) => current && ({
        ...current,
        status: "COMPLETED",
        material_confirmado: result.material_confirmado,
        decision_efectiva: result.decision_efectiva,
      }));
      setNotice("Revisión enviada. La máquina ya puede consultar el resultado.");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setReviewing(false);
    }
  }

  if (loading) {
    return <Page><LoadingState label="Consultando tu sesión de máquina..." /></Page>;
  }

  const pendingReviewInProgress = Boolean(
    pendingObject && pendingObject.status !== "COMPLETED",
  );
  const chamberReady = hasRecentEmptyChamberReport(machineSession);
  const availabilityPromptVisible = Boolean(
    machineSession?.estado === "ACTIVE"
      && chamberReady
      && !pendingReviewInProgress
      && !availabilityAcknowledged,
  );

  return (
    <Page>
      <PageHeading title="Escanear máquina" subtitle="Escanea el QR fijo de la máquina para reservarla durante 30 minutos." />
      {machineSession?.estado === "ACTIVE" ? (
        <Card>
          <Text style={styles.sectionTitle}>Sesión activa</Text>
          <Text style={styles.body}>Máquina: <Text style={styles.machineId}>{machineSession.machine_id}</Text></Text>
          <Text style={styles.body}>Vence a las {formatExpiry(machineSession.fecha_expiracion)}.</Text>
          <Text style={styles.body}>
            {pendingReviewInProgress
              ? "Esperando que confirmes el objeto antes de continuar."
              : chamberReady
                ? "El ESP32 confirma que la cámara está vacía."
                : machineSession.estado_camara === "OCCUPIED"
                  ? "La cámara está ocupada; espera a que el ESP32 confirme que quedó vacía."
                  : machineSession.estado_camara === "EMPTY"
                    ? "El último aviso de cámara vacía venció; esperando una actualización del ESP32."
                    : "Esperando que el ESP32 informe el estado de la cámara."}
          </Text>
          {pendingObject && (
            <View style={styles.reviewCard}>
              <Text style={styles.sectionTitle}>Objeto detectado</Text>
              {pendingObject.status === "PENDING" ? (
                <>
                  {pendingImageLoading ? (
                    <Text style={styles.body}>Cargando foto…</Text>
                  ) : pendingImageUri ? (
                    <Image
                      source={{ uri: pendingImageUri }}
                      style={styles.reviewImage}
                      resizeMode="contain"
                    />
                  ) : null}
                  <Text style={styles.body}>
                    El modelo sugiere {pendingObject.prediction.class_name} (
                    {(pendingObject.prediction.confidence * 100).toFixed(1)}%). Confirma el material
                    para que la máquina reciba el resultado.
                  </Text>
                  <View style={styles.materialOptions}>
                    {MATERIAL_OPTIONS.map((material) => (
                      <AppButton
                        key={material.value}
                        onPress={() => confirmMaterial(material.value)}
                        title={`Confirmar ${material.label}`}
                        variant="secondary"
                        loading={reviewing}
                        disabled={reviewing}
                      />
                    ))}
                  </View>
                </>
              ) : pendingObject.status === "PROCESSING" ? (
                <Text style={styles.body}>Guardando la revisión…</Text>
              ) : (
                <>
                  <Text style={styles.body}>
                    Confirmaste {pendingObject.material_confirmado}. Resultado para la máquina:{" "}
                    {pendingObject.decision_efectiva?.status || "guardado"}.
                  </Text>
                  <Text style={styles.body}>Predicción original: {pendingObject.prediction.class_name}.</Text>
                </>
              )}
            </View>
          )}
          {chamberReady && !pendingReviewInProgress && availabilityAcknowledged ? (
            <AppButton
              onPress={closeSession}
              title="Finalizar sesión y calcular puntos"
              variant="danger"
              loading={submitting}
            />
          ) : null}
        </Card>
      ) : (
        <>
          {!permission ? (
            <Card><Text style={styles.body}>Preparando la cámara...</Text></Card>
          ) : !permission.granted ? (
            <Card>
              <Text style={styles.body}>Necesitamos acceso a la cámara para leer el código QR.</Text>
              <AppButton onPress={requestPermission} title="Permitir cámara" />
            </Card>
          ) : (
            <View style={styles.cameraFrame}>
              {scannedValue ? (
                <View style={styles.scanned}>
                  <Text style={styles.scannedTitle}>Código leído</Text>
                  <Text selectable style={styles.scannedValue}>{scannedValue}</Text>
                  {!submitting && <AppButton onPress={() => { setScannedValue(""); setError(""); }} title="Escanear otro código" variant="secondary" />}
                </View>
              ) : (
                <CameraView
                  barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
                  onBarcodeScanned={handleBarcode}
                  style={StyleSheet.absoluteFill}
                />
              )}
            </View>
          )}
        </>
      )}
      {error ? <Notice>{error}</Notice> : null}
      {notice ? <Notice tone="success">{notice}</Notice> : null}
      <Modal
        animationType="fade"
        onRequestClose={acknowledgeAvailability}
        transparent={false}
        visible={availabilityPromptVisible}
      >
        <View style={styles.availabilityScreen}>
          <Text style={styles.availabilityTitle}>Cámara vacía</Text>
          <Text style={styles.availabilityMessage}>
            El ESP32 confirmó que la cámara está vacía y la máquina puede continuar.
          </Text>
          <AppButton
            onPress={acknowledgeAvailability}
            title="Insertar siguiente objeto"
          />
          <AppButton
            disabled={!chamberReady || pendingReviewInProgress}
            loading={submitting}
            onPress={closeSession}
            title="Finalizar sesión y calcular puntos"
            variant="danger"
          />
        </View>
      </Modal>
      <Card>
        <Text style={styles.sectionTitle}>Qué controla esta sesión</Text>
        <Text style={styles.body}>
          La reserva dura 30 minutos. Cuando llega una foto para revisión, tienes hasta 10 minutos para confirmar el material. Al finalizar la sesión, los objetos aceptados suman los puntos configurados para su categoría.
        </Text>
      </Card>
    </Page>
  );
}

const styles = StyleSheet.create({
  cameraFrame: { backgroundColor: "#101512", borderRadius: 18, height: 330, overflow: "hidden", position: "relative" },
  scanned: { alignItems: "center", flex: 1, gap: 14, justifyContent: "center", padding: 18 },
  scannedTitle: { color: colors.surface, fontSize: 19, fontWeight: "800" },
  scannedValue: { color: colors.surface, fontSize: 14, textAlign: "center" },
  machineId: { color: colors.ink, fontWeight: "800" },
  sectionTitle: { color: colors.ink, fontSize: 16, fontWeight: "800" },
  body: { color: colors.muted, fontSize: 14, lineHeight: 21 },
  reviewCard: { backgroundColor: colors.surface, borderRadius: 14, gap: 12, padding: 14 },
  reviewImage: { alignSelf: "center", backgroundColor: "#101512", borderRadius: 10, height: 220, width: "100%" },
  materialOptions: { gap: 8 },
  availabilityScreen: {
    alignItems: "stretch",
    backgroundColor: colors.background,
    flex: 1,
    gap: 18,
    justifyContent: "center",
    padding: 24,
  },
  availabilityTitle: { color: colors.ink, fontSize: 28, fontWeight: "800", textAlign: "center" },
  availabilityMessage: { color: colors.muted, fontSize: 17, lineHeight: 25, textAlign: "center" },
});
