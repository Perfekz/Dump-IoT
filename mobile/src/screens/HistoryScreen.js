import React, { useCallback, useEffect, useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { AppButton, Card, EmptyState, LoadingState, Notice, Page, PageHeading } from "../components/Shared";
import { apiRequest } from "../services/api";
import { colors } from "../theme";

function isoDateRange(value, endOfDay) {
  if (!value) return "";
  const date = new Date(`${value}T${endOfDay ? "23:59:59" : "00:00:00"}`);
  return Number.isNaN(date.getTime()) ? "" : date.toISOString();
}

function isValidDate(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return false;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year
    && date.getUTCMonth() === month - 1
    && date.getUTCDate() === day;
}

function formatDate(value) {
  return new Date(value).toLocaleString("es-MX", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function HistoryScreen({ token }) {
  const [categories, setCategories] = useState([]);
  const [items, setItems] = useState([]);
  const [categoryId, setCategoryId] = useState(null);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [categoryError, setCategoryError] = useState("");

  const loadCategories = useCallback(async () => {
    try {
      setCategories(await apiRequest("/categories"));
      setCategoryError("");
    } catch (loadError) {
      setCategoryError(loadError.message || "No se pudieron cargar los materiales.");
    }
  }, []);

  const loadHistory = useCallback(async (filters = {}) => {
    setLoading(true);
    setError("");
    try {
      const query = { limit: 100, offset: 0 };
      if (filters.categoryId) query.id_categoria = filters.categoryId;
      if (filters.startDate) query.desde = isoDateRange(filters.startDate, false);
      if (filters.endDate) query.hasta = isoDateRange(filters.endDate, true);
      setItems(await apiRequest("/me/recycling-history", { token, query }));
    } catch (loadError) {
      setError(loadError.message || "No se pudo cargar el historial.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadCategories();
    loadHistory();
  }, [loadCategories, loadHistory]);

  function applyFilters() {
    if ((startDate && !isValidDate(startDate)) || (endDate && !isValidDate(endDate))) {
      setError("Usa el formato de fecha AAAA-MM-DD.");
      return;
    }
    if (startDate && endDate && startDate > endDate) {
      setError("La fecha inicial no puede ser posterior a la fecha final.");
      return;
    }
    loadHistory({ categoryId, startDate: startDate.trim(), endDate: endDate.trim() });
  }

  return (
    <Page>
      <PageHeading title="Historial de reciclajes" subtitle="Filtra tus movimientos por material o fecha." />
      <Card>
        <Text style={styles.filterTitle}>Material</Text>
        {categoryError ? <Notice>{categoryError}</Notice> : null}
        <View style={styles.chips}>
          <FilterChip label="Todos" selected={!categoryId} onPress={() => setCategoryId(null)} />
          {categories.map((category) => (
            <FilterChip
              key={category.id_categoria}
              label={category.nombre_categoria}
              selected={categoryId === category.id_categoria}
              onPress={() => setCategoryId(category.id_categoria)}
            />
          ))}
        </View>
        <View style={styles.dateFields}>
          <View style={styles.dateField}>
            <Text style={styles.filterTitle}>Desde</Text>
            <TextInput
              keyboardType="numbers-and-punctuation"
              onChangeText={setStartDate}
              placeholder="AAAA-MM-DD"
              placeholderTextColor="#95A199"
              style={styles.input}
              value={startDate}
            />
          </View>
          <View style={styles.dateField}>
            <Text style={styles.filterTitle}>Hasta</Text>
            <TextInput
              keyboardType="numbers-and-punctuation"
              onChangeText={setEndDate}
              placeholder="AAAA-MM-DD"
              placeholderTextColor="#95A199"
              style={styles.input}
              value={endDate}
            />
          </View>
        </View>
        <AppButton onPress={applyFilters} title="Aplicar filtros" />
      </Card>
      {error ? <Notice>{error}</Notice> : null}
      {loading ? <LoadingState label="Cargando historial..." /> : null}
      {!loading && !error && items.length === 0 ? (
        <EmptyState title="No hay movimientos para mostrar" description="Prueba con otros filtros o vuelve más tarde." />
      ) : null}
      {!loading && !error ? items.map((item) => (
        <Card key={item.id_transaccion}>
          <View style={styles.historyHeader}>
            <Text style={styles.historyDate}>{formatDate(item.fecha_transaccion)}</Text>
            <Text style={styles.points}>+{item.puntos_totales} pts</Text>
          </View>
          {item.detalles.map((detail, index) => (
            <View key={`${item.id_transaccion}-${detail.id_categoria}-${index}`} style={styles.detailRow}>
              <Text style={styles.detailName}>{detail.nombre_categoria} · {detail.cantidad_categoria}</Text>
              <Text style={styles.detailPoints}>{detail.puntos_generados} pts</Text>
            </View>
          ))}
        </Card>
      )) : null}
    </Page>
  );
}

function FilterChip({ label, selected, onPress }) {
  return (
    <Pressable onPress={onPress} style={[styles.chip, selected && styles.chipSelected]}>
      <Text style={[styles.chipText, selected && styles.chipTextSelected]}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  filterTitle: { color: colors.ink, fontSize: 13, fontWeight: "700" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: { backgroundColor: colors.background, borderColor: colors.border, borderRadius: 18, borderWidth: 1, paddingHorizontal: 12, paddingVertical: 8 },
  chipSelected: { backgroundColor: colors.greenSoft, borderColor: colors.green },
  chipText: { color: colors.muted, fontSize: 13 },
  chipTextSelected: { color: colors.greenDark, fontWeight: "700" },
  dateFields: { flexDirection: "row", gap: 10 },
  dateField: { flex: 1, gap: 6 },
  input: { borderColor: colors.border, borderRadius: 10, borderWidth: 1, color: colors.ink, minHeight: 44, paddingHorizontal: 10 },
  historyHeader: { alignItems: "center", flexDirection: "row", justifyContent: "space-between" },
  historyDate: { color: colors.ink, flex: 1, fontSize: 14, fontWeight: "700" },
  points: { color: colors.greenDark, fontSize: 14, fontWeight: "800" },
  detailRow: { borderTopColor: colors.border, borderTopWidth: 1, flexDirection: "row", justifyContent: "space-between", paddingTop: 9 },
  detailName: { color: colors.muted, fontSize: 14 },
  detailPoints: { color: colors.ink, fontSize: 13, fontWeight: "600" },
});
