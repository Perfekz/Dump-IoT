import React, { useCallback, useEffect, useState } from "react";
import { RefreshControl, StyleSheet, Text, View } from "react-native";
import { AppButton, Card, EmptyState, LoadingState, Notice, Page, PageHeading } from "../components/Shared";
import { apiRequest } from "../services/api";
import { colors } from "../theme";

function formatDate(value) {
  return new Date(value).toLocaleDateString("es-MX", { day: "numeric", month: "short", year: "numeric" });
}

export default function HomeScreen({ token, user, onNavigate, onUserUpdated }) {
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const loadRecent = useCallback(async () => {
    setError("");
    try {
      const [profile, items] = await Promise.all([
        apiRequest("/users/me", { token }),
        apiRequest("/me/recycling-history", { token, query: { limit: 3, offset: 0 } }),
      ]);
      onUserUpdated(profile);
      setHistory(items);
    } catch (loadError) {
      setError(loadError.message || "No se pudo cargar tu resumen.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [onUserUpdated, token]);

  useEffect(() => { loadRecent(); }, [loadRecent]);

  async function refresh() {
    setRefreshing(true);
    await loadRecent();
  }

  return (
    <Page refreshControl={<RefreshControl onRefresh={refresh} refreshing={refreshing} tintColor={colors.green} />}>
      <PageHeading title={`¡Bienvenido, ${user.nombre}!`} subtitle="Este es tu resumen de reciclaje." />
      <Card style={styles.pointsCard}>
        <View style={styles.pointsTop}>
          <View>
            <Text style={styles.lightLabel}>Mis puntos</Text>
            <Text style={styles.points}>{user.puntos_disponibles ?? user.puntos_acumulados - user.puntos_canjeados} pts</Text>
          </View>
          <View style={styles.pointsIcon}><Text style={styles.pointsIconText}>★</Text></View>
        </View>
        <AppButton onPress={() => onNavigate("rewards")} title="Ver recompensas" variant="secondary" />
      </Card>
      <Card>
        <Text style={styles.sectionTitle}>¿Listo para reciclar?</Text>
        <Text style={styles.body}>Escanea el código QR fijo de una máquina para reservarla durante 10 minutos.</Text>
        <AppButton onPress={() => onNavigate("scanner")} title="Escanear máquina" />
        <Text style={styles.note}>
          La reserva está disponible. Las clasificaciones y la acreditación de puntos aún no se asocian a esta sesión.
        </Text>
      </Card>
      <View style={styles.sectionHeader}>
        <Text style={styles.sectionTitle}>Mis últimos reciclajes</Text>
        <Text onPress={() => onNavigate("history")} style={styles.link}>Ver historial</Text>
      </View>
      {loading ? <LoadingState label="Cargando tu actividad..." /> : null}
      {error ? <Notice>{error}</Notice> : null}
      {!loading && !error && history.length === 0 ? (
        <EmptyState title="Aún no tienes reciclajes registrados" description="Aquí aparecerán los movimientos asociados a tu cuenta." />
      ) : null}
      {!loading && !error ? history.map((item) => (
        <Card key={item.id_transaccion} style={styles.historyCard}>
          <View style={styles.historyTop}>
            <Text style={styles.historyDate}>{formatDate(item.fecha_transaccion)}</Text>
            <Text style={styles.earned}>+{item.puntos_totales} pts</Text>
          </View>
          <Text style={styles.body}>
            {item.detalles.map((detail) => `${detail.cantidad_categoria} ${detail.nombre_categoria}`).join(" · ")}
          </Text>
        </Card>
      )) : null}
    </Page>
  );
}

const styles = StyleSheet.create({
  pointsCard: { backgroundColor: colors.green, borderColor: colors.green, padding: 18 },
  pointsTop: { alignItems: "center", flexDirection: "row", justifyContent: "space-between" },
  lightLabel: { color: "#D8F2E2", fontSize: 14, fontWeight: "600" },
  points: { color: colors.surface, fontSize: 34, fontWeight: "900", marginTop: 2 },
  pointsIcon: { alignItems: "center", backgroundColor: colors.yellow, borderRadius: 24, height: 48, justifyContent: "center", width: 48 },
  pointsIconText: { color: colors.ink, fontSize: 25, fontWeight: "900" },
  sectionHeader: { alignItems: "center", flexDirection: "row", justifyContent: "space-between" },
  sectionTitle: { color: colors.ink, fontSize: 17, fontWeight: "800" },
  body: { color: colors.muted, fontSize: 14, lineHeight: 20 },
  note: { color: colors.muted, fontSize: 12, lineHeight: 17 },
  link: { color: colors.greenDark, fontSize: 14, fontWeight: "700" },
  historyCard: { gap: 7, padding: 14 },
  historyTop: { alignItems: "center", flexDirection: "row", justifyContent: "space-between" },
  historyDate: { color: colors.ink, fontSize: 14, fontWeight: "700" },
  earned: { color: colors.greenDark, fontSize: 14, fontWeight: "800" },
});
