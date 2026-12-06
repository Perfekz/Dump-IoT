import React, { useCallback, useEffect, useState } from "react";
import { Alert, Modal, Pressable, StyleSheet, Text, View } from "react-native";
import { AppButton, Card, EmptyState, LoadingState, Notice, Page, PageHeading } from "../components/Shared";
import { apiRequest } from "../services/api";
import { colors } from "../theme";

function formatDate(value) {
  return new Date(value).toLocaleDateString("es-MX", { day: "numeric", month: "short", year: "numeric" });
}

export default function RewardsScreen({
  token,
  user,
  onUserUpdated,
  anonymousSession,
  onCreateAccount,
}) {
  const guest = Boolean(anonymousSession);
  const [tab, setTab] = useState("catalog");
  const [prizes, setPrizes] = useState([]);
  const [redemptions, setRedemptions] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [redeeming, setRedeeming] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      if (guest) {
        setPrizes(await apiRequest("/prizes"));
        setRedemptions([]);
      } else {
        const [profile, catalog, history] = await Promise.all([
          apiRequest("/users/me", { token }),
          apiRequest("/prizes", { token }),
          apiRequest("/me/reward-history", { token, query: { limit: 50, offset: 0 } }),
        ]);
        onUserUpdated(profile);
        setPrizes(catalog);
        setRedemptions(history);
      }
    } catch (loadError) {
      setError(loadError.message || "No se pudieron cargar las recompensas.");
    } finally {
      setLoading(false);
    }
  }, [guest, onUserUpdated, token]);

  useEffect(() => { load(); }, [load]);

  async function redeem() {
    if (!selected || redeeming) return;
    setRedeeming(true);
    setError("");
    try {
      await apiRequest(`/me/redemptions/${selected.id_premio}`, { method: "POST", token });
      setSelected(null);
      await load();
      Alert.alert("Canje realizado", "Tu canje se registró correctamente.");
    } catch (redeemError) {
      setError(redeemError.message || "No se pudo completar el canje.");
    } finally {
      setRedeeming(false);
    }
  }

  function confirmRedeem() {
    Alert.alert(
      "Confirmar canje",
      `¿Quieres canjear ${selected.nombre_premio} por ${selected.puntos_requeridos} puntos?`,
      [
        { text: "Cancelar", style: "cancel" },
        { text: "Canjear", onPress: redeem },
      ],
    );
  }

  return (
    <Page>
      <PageHeading
        title={guest ? "Premios" : "Mis puntos"}
        subtitle={guest
          ? "Consulta los premios disponibles en Dump-IoT."
          : `Tienes ${user.puntos_disponibles ?? user.puntos_acumulados - user.puntos_canjeados} puntos disponibles.`}
      />
      {!guest ? (
        <View style={styles.tabs}>
          <Tab title="Recompensas" selected={tab === "catalog"} onPress={() => setTab("catalog")} />
          <Tab title="Historial" selected={tab === "history"} onPress={() => setTab("history")} />
        </View>
      ) : null}
      {guest ? (
        <Notice tone="success">
          Los puntos y canjes requieren una cuenta. Si te interesa alguno de estos premios, crea una cuenta.
        </Notice>
      ) : null}
      {error ? <Notice>{error}</Notice> : null}
      {loading ? <LoadingState label="Cargando recompensas..." /> : null}
      {!loading && tab === "catalog" && prizes.length === 0 ? (
        <EmptyState title="No hay recompensas disponibles" description="Vuelve más tarde para revisar el catálogo." />
      ) : null}
      {!loading && tab === "catalog" ? prizes.map((prize) => (
        <Card key={prize.id_premio} style={styles.prizeCard}>
          <View style={styles.prizeIcon}><Text style={styles.prizeIconText}>★</Text></View>
          <Text style={styles.prizeTitle}>{prize.nombre_premio}</Text>
          <Text style={styles.description} numberOfLines={3}>{prize.descripcion}</Text>
          <View style={styles.prizeFooter}>
            <Text style={styles.cost}>{prize.puntos_requeridos} pts</Text>
            <AppButton compact onPress={() => setSelected(prize)} title="Ver premio" />
          </View>
        </Card>
      )) : null}
      {guest && !loading && prizes.length > 0 ? (
        <AppButton onPress={onCreateAccount} title="Crear cuenta para canjear" />
      ) : null}
      {!loading && tab === "history" && redemptions.length === 0 ? (
        <EmptyState title="Todavía no tienes canjes" description="Tus recompensas canjeadas aparecerán aquí." />
      ) : null}
      {!loading && tab === "history" ? redemptions.map((item) => (
        <Card key={item.id_recompensa} style={styles.historyCard}>
          <View style={styles.historyHead}>
            <Text style={styles.prizeTitle}>{item.nombre_premio}</Text>
            <Text style={styles.cost}>-{item.puntos_canjeados} pts</Text>
          </View>
          <Text style={styles.description}>{formatDate(item.fecha_canje)}</Text>
        </Card>
      )) : null}
      <Modal animationType="slide" onRequestClose={() => setSelected(null)} transparent visible={Boolean(selected)}>
        <View style={styles.modalBackdrop}>
          <Pressable onPress={() => setSelected(null)} style={StyleSheet.absoluteFill} />
          {selected ? (
            <View style={styles.modalCard}>
              <Text style={styles.modalTitle}>{selected.nombre_premio}</Text>
              <Text style={styles.description}>{selected.descripcion}</Text>
              <Text style={styles.modalCost}>{selected.puntos_requeridos} puntos</Text>
              {guest ? (
                <>
                  <Notice tone="success">
                    Para guardar puntos y canjear este premio, necesitas una cuenta.
                  </Notice>
                  <AppButton onPress={onCreateAccount} title="Crear cuenta" />
                </>
              ) : null}
              {!guest && selected.puntos_requeridos > (
                user.puntos_disponibles ?? user.puntos_acumulados - user.puntos_canjeados
              ) ? (
                <Notice>No tienes suficientes puntos para este premio.</Notice>
              ) : null}
              {!guest ? (
                <AppButton
                  disabled={selected.puntos_requeridos > (
                    user.puntos_disponibles ?? user.puntos_acumulados - user.puntos_canjeados
                  )}
                  loading={redeeming}
                  onPress={confirmRedeem}
                  title="Canjear premio"
                />
              ) : null}
              <AppButton onPress={() => setSelected(null)} title="Volver" variant="secondary" />
            </View>
          ) : null}
        </View>
      </Modal>
    </Page>
  );
}

function Tab({ title, selected, onPress }) {
  return (
    <Pressable onPress={onPress} style={[styles.tab, selected && styles.tabSelected]}>
      <Text style={[styles.tabText, selected && styles.tabTextSelected]}>{title}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  tabs: { backgroundColor: "#EAF0EA", borderRadius: 13, flexDirection: "row", padding: 4 },
  tab: { alignItems: "center", borderRadius: 10, flex: 1, paddingVertical: 10 },
  tabSelected: { backgroundColor: colors.surface },
  tabText: { color: colors.muted, fontSize: 14, fontWeight: "600" },
  tabTextSelected: { color: colors.greenDark, fontWeight: "800" },
  prizeCard: { alignItems: "flex-start" },
  prizeIcon: { alignItems: "center", backgroundColor: "#FFF7D6", borderRadius: 22, height: 44, justifyContent: "center", width: 44 },
  prizeIconText: { color: "#A77A00", fontSize: 24, fontWeight: "900" },
  prizeTitle: { color: colors.ink, fontSize: 16, fontWeight: "800" },
  description: { color: colors.muted, fontSize: 14, lineHeight: 20 },
  prizeFooter: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", width: "100%" },
  cost: { color: colors.greenDark, fontSize: 15, fontWeight: "800" },
  historyCard: { gap: 7 },
  historyHead: { alignItems: "center", flexDirection: "row", justifyContent: "space-between" },
  modalBackdrop: { backgroundColor: "#0008", flex: 1, justifyContent: "flex-end" },
  modalCard: { backgroundColor: colors.surface, borderTopLeftRadius: 22, borderTopRightRadius: 22, gap: 15, padding: 22, paddingBottom: 34 },
  modalTitle: { color: colors.ink, fontSize: 22, fontWeight: "900" },
  modalCost: { color: colors.greenDark, fontSize: 17, fontWeight: "800" },
});
