import React, { useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { CameraView, useCameraPermissions } from "expo-camera";
import { AppButton, Card, Notice, Page, PageHeading } from "../components/Shared";
import { colors } from "../theme";

export default function ScannerScreen() {
  const [permission, requestPermission] = useCameraPermissions();
  const [scannedValue, setScannedValue] = useState("");

  if (!permission) {
    return <Page><PageHeading title="Escanear máquina" subtitle="Preparando la cámara..." /></Page>;
  }

  if (!permission.granted) {
    return (
      <Page>
        <PageHeading title="Escanear máquina" subtitle="Necesitamos acceso a la cámara para leer el código QR." />
        <AppButton onPress={requestPermission} title="Permitir cámara" />
      </Page>
    );
  }

  return (
    <Page>
      <PageHeading title="Escanear máquina" subtitle="Apunta la cámara al código QR de la máquina." />
      <View style={styles.cameraFrame}>
        {scannedValue ? (
          <View style={styles.scanned}>
            <Text style={styles.scannedTitle}>Código leído</Text>
            <Text selectable style={styles.scannedValue}>{scannedValue}</Text>
            <AppButton onPress={() => setScannedValue("")} title="Escanear otro código" variant="secondary" />
          </View>
        ) : (
          <CameraView
            barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
            onBarcodeScanned={({ data }) => setScannedValue(data)}
            style={StyleSheet.absoluteFill}
          />
        )}
      </View>
      <Card>
        <Text style={styles.sectionTitle}>El flujo de máquina aún no está disponible</Text>
        <Text style={styles.body}>
          La API actual no permite reservar una máquina ni vincular una sesión QR con tu cuenta. Leer el código no inicia un reciclaje ni acredita puntos.
        </Text>
        {scannedValue ? <Notice tone="success">El QR se leyó correctamente. No se envió ninguna sesión al servidor.</Notice> : null}
      </Card>
    </Page>
  );
}

const styles = StyleSheet.create({
  cameraFrame: { backgroundColor: "#101512", borderRadius: 18, height: 330, overflow: "hidden", position: "relative" },
  scanned: { alignItems: "center", flex: 1, gap: 14, justifyContent: "center", padding: 18 },
  scannedTitle: { color: colors.surface, fontSize: 19, fontWeight: "800" },
  scannedValue: { color: colors.surface, fontSize: 14, textAlign: "center" },
  sectionTitle: { color: colors.ink, fontSize: 16, fontWeight: "800" },
  body: { color: colors.muted, fontSize: 14, lineHeight: 21 },
});
