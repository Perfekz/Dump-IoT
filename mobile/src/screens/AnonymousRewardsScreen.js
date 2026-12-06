import React from "react";
import { StyleSheet, Text } from "react-native";
import { AppButton, Card, Notice, Page, PageHeading } from "../components/Shared";
import { colors } from "../theme";

export default function AnonymousRewardsScreen({ onCreateAccount, onExitGuest }) {
  return (
    <Page>
      <PageHeading title="Premios" subtitle="Consulta los premios disponibles en Dump-IoT." />
      <Card>
        <Text style={styles.title}>Explora los premios con una cuenta</Text>
        <Text style={styles.description}>
          Los puntos y canjes están disponibles solo para cuentas registradas.
        </Text>
        <Notice>
          En este momento, el catálogo también requiere iniciar sesión. Crea una cuenta si quieres consultar los premios.
        </Notice>
        <AppButton onPress={onCreateAccount} title="Crear cuenta" />
        <AppButton onPress={onExitGuest} title="Volver al inicio de sesión" variant="secondary" />
      </Card>
    </Page>
  );
}

const styles = StyleSheet.create({
  title: { color: colors.ink, fontSize: 17, fontWeight: "800" },
  description: { color: colors.muted, fontSize: 14, lineHeight: 20 },
});
