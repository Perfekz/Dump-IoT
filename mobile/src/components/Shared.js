import React from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { colors } from "../theme";

export function Page({ children, refreshControl }) {
  return (
    <ScrollView
      contentContainerStyle={styles.page}
      keyboardShouldPersistTaps="handled"
      refreshControl={refreshControl}
    >
      {children}
    </ScrollView>
  );
}

export function PageHeading({ title, subtitle }) {
  return (
    <View style={styles.heading}>
      <Text style={styles.title}>{title}</Text>
      {subtitle ? <Text style={styles.subtitle}>{subtitle}</Text> : null}
    </View>
  );
}

export function Card({ children, style }) {
  return <View style={[styles.card, style]}>{children}</View>;
}

export function AppButton({
  title,
  onPress,
  variant = "primary",
  disabled = false,
  loading = false,
  compact = false,
}) {
  const secondary = variant === "secondary";
  const danger = variant === "danger";
  return (
    <Pressable
      accessibilityRole="button"
      disabled={disabled || loading}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        compact && styles.buttonCompact,
        secondary && styles.buttonSecondary,
        danger && styles.buttonDanger,
        (disabled || loading) && styles.buttonDisabled,
        pressed && !disabled && !loading && styles.buttonPressed,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={secondary ? colors.greenDark : colors.surface} />
      ) : (
        <Text style={[styles.buttonText, secondary && styles.buttonTextSecondary, danger && styles.buttonTextDanger]}>
          {title}
        </Text>
      )}
    </Pressable>
  );
}

export function Field({
  label,
  value,
  onChangeText,
  placeholder,
  secureTextEntry,
  keyboardType,
  autoCapitalize = "none",
}) {
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        autoCapitalize={autoCapitalize}
        keyboardType={keyboardType}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor="#95A199"
        secureTextEntry={secureTextEntry}
        style={styles.input}
        value={value}
      />
    </View>
  );
}

export function Notice({ children, tone = "error" }) {
  const success = tone === "success";
  return (
    <View style={[styles.notice, success ? styles.noticeSuccess : styles.noticeError]}>
      <Text style={[styles.noticeText, success ? styles.noticeTextSuccess : styles.noticeTextError]}>
        {children}
      </Text>
    </View>
  );
}

export function LoadingState({ label = "Cargando..." }) {
  return (
    <View style={styles.loading}>
      <ActivityIndicator color={colors.green} size="large" />
      <Text style={styles.subtitle}>{label}</Text>
    </View>
  );
}

export function EmptyState({ title, description }) {
  return (
    <View style={styles.empty}>
      <Text style={styles.emptyTitle}>{title}</Text>
      {description ? <Text style={styles.subtitle}>{description}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  page: { gap: 16, padding: 20, paddingBottom: 36 },
  heading: { gap: 5, marginBottom: 2 },
  title: { color: colors.ink, fontSize: 24, fontWeight: "800" },
  subtitle: { color: colors.muted, fontSize: 14, lineHeight: 20 },
  card: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderRadius: 18,
    borderWidth: 1,
    gap: 12,
    padding: 16,
  },
  button: {
    alignItems: "center",
    backgroundColor: colors.green,
    borderRadius: 12,
    justifyContent: "center",
    minHeight: 48,
    paddingHorizontal: 18,
    paddingVertical: 12,
  },
  buttonCompact: { minHeight: 38, paddingHorizontal: 13, paddingVertical: 8 },
  buttonSecondary: { backgroundColor: colors.greenSoft, borderColor: "#C9E3D3", borderWidth: 1 },
  buttonDanger: { backgroundColor: colors.dangerSoft, borderColor: "#F1CACA", borderWidth: 1 },
  buttonDisabled: { opacity: 0.55 },
  buttonPressed: { opacity: 0.82 },
  buttonText: { color: colors.surface, fontSize: 15, fontWeight: "700" },
  buttonTextSecondary: { color: colors.greenDark },
  buttonTextDanger: { color: colors.danger },
  field: { gap: 6 },
  label: { color: colors.ink, fontSize: 13, fontWeight: "700" },
  input: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderRadius: 11,
    borderWidth: 1,
    color: colors.ink,
    fontSize: 15,
    minHeight: 46,
    paddingHorizontal: 12,
  },
  notice: { borderRadius: 12, padding: 12 },
  noticeError: { backgroundColor: colors.dangerSoft },
  noticeSuccess: { backgroundColor: colors.greenSoft },
  noticeText: { fontSize: 14, lineHeight: 20 },
  noticeTextError: { color: colors.danger },
  noticeTextSuccess: { color: colors.greenDark },
  loading: { alignItems: "center", gap: 12, justifyContent: "center", minHeight: 220 },
  empty: { alignItems: "center", backgroundColor: colors.greenSoft, borderRadius: 14, gap: 5, padding: 18 },
  emptyTitle: { color: colors.ink, fontSize: 15, fontWeight: "700", textAlign: "center" },
});
