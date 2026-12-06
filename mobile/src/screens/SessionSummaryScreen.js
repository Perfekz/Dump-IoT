import React from "react";
import { StyleSheet, Text, View } from "react-native";
import { AppButton, Card, LoadingState, Notice, Page, PageHeading } from "../components/Shared";
import { colors } from "../theme";

export default function SessionSummaryScreen({ summary, loading, error, onReturnHome }) {
  const rows = [
    { label: "Botellas plásticas", value: summary.plasticBottles },
    { label: "Latas", value: summary.cans },
    { label: "Objetos inválidos", value: summary.invalidObjects },
    {
      label: "Puntos obtenidos de la sesión",
      value: summary.points === null ? null : `${summary.points} pts`,
    },
  ];

  return (
    <Page>
      <PageHeading title="Resumen de la sesión" subtitle="Este fue el resultado de tu reciclaje." />
      <Card>
        {rows.map((row) => (
          <View key={row.label} style={styles.row}>
            <Text style={styles.label}>{row.label}</Text>
            <Text style={styles.value}>{row.value === null ? "—" : row.value}</Text>
          </View>
        ))}
      </Card>
      {loading ? <LoadingState label="Cargando el detalle de la sesión..." /> : null}
      {error ? <Notice>{error}</Notice> : null}
      <AppButton onPress={onReturnHome} title="Volver al inicio" />
    </Page>
  );
}

const styles = StyleSheet.create({
  row: {
    alignItems: "center",
    borderBottomColor: colors.border,
    borderBottomWidth: 1,
    flexDirection: "row",
    justifyContent: "space-between",
    minHeight: 44,
    paddingVertical: 8,
  },
  label: { color: colors.ink, flex: 1, fontSize: 14, fontWeight: "600", paddingRight: 12 },
  value: { color: colors.greenDark, fontSize: 15, fontWeight: "800", textAlign: "right" },
});
