import React, { useState } from "react";
import { Alert, StyleSheet, Text } from "react-native";
import { AppButton, Card, Field, Notice, Page, PageHeading } from "../components/Shared";
import { apiRequest } from "../services/api";
import { colors } from "../theme";

export default function ProfileScreen({ token, user, onUserUpdated, onLogout }) {
  const [editing, setEditing] = useState(false);
  const [nombre, setNombre] = useState(user.nombre);
  const [correo, setCorreo] = useState(user.correo);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [passwordLoading, setPasswordLoading] = useState(false);
  const [error, setError] = useState("");

  async function saveProfile() {
    setLoading(true);
    setError("");
    try {
      const updated = await apiRequest("/users/me", {
        method: "PATCH",
        token,
        body: { nombre: nombre.trim(), correo: correo.trim() },
      });
      onUserUpdated(updated);
      setEditing(false);
      Alert.alert("Perfil actualizado", "Tus datos se guardaron correctamente.");
    } catch (saveError) {
      setError(saveError.message || "No se pudo actualizar el perfil.");
    } finally {
      setLoading(false);
    }
  }

  async function savePassword() {
    setPasswordLoading(true);
    setError("");
    try {
      await apiRequest("/auth/password", {
        method: "POST",
        token,
        body: { contrasena_actual: currentPassword, contrasena_nueva: newPassword },
      });
      setCurrentPassword("");
      setNewPassword("");
      Alert.alert("Contraseña actualizada", "Tu contraseña se cambió correctamente.");
    } catch (saveError) {
      setError(saveError.message || "No se pudo cambiar la contraseña.");
    } finally {
      setPasswordLoading(false);
    }
  }

  return (
    <Page>
      <PageHeading title="Mi perfil" subtitle="Consulta y actualiza la información de tu cuenta." />
      {error ? <Notice>{error}</Notice> : null}
      <Card>
        <Text style={styles.sectionTitle}>Información de usuario</Text>
        {editing ? (
          <>
            <Field autoCapitalize="words" label="Nombre" onChangeText={setNombre} value={nombre} />
            <Field
              keyboardType="email-address"
              label="Correo electrónico"
              onChangeText={setCorreo}
              value={correo}
            />
            <AppButton loading={loading} onPress={saveProfile} title="Guardar cambios" />
            <AppButton
              onPress={() => {
                setEditing(false);
                setNombre(user.nombre);
                setCorreo(user.correo);
              }}
              title="Cancelar"
              variant="secondary"
            />
          </>
        ) : (
          <>
            <ProfileRow label="Nombre" value={user.nombre} />
            <ProfileRow label="Correo" value={user.correo} />
            <ProfileRow label="Cuenta" value="Usuario registrado" />
            <AppButton onPress={() => setEditing(true)} title="Editar perfil" variant="secondary" />
          </>
        )}
      </Card>
      <Card>
        <Text style={styles.sectionTitle}>Cambiar contraseña</Text>
        <Field label="Contraseña actual" onChangeText={setCurrentPassword} secureTextEntry value={currentPassword} />
        <Field
          label="Nueva contraseña"
          onChangeText={setNewPassword}
          placeholder="Al menos 8 caracteres"
          secureTextEntry
          value={newPassword}
        />
        <AppButton
          disabled={!currentPassword || newPassword.length < 8}
          loading={passwordLoading}
          onPress={savePassword}
          title="Actualizar contraseña"
          variant="secondary"
        />
      </Card>
      <AppButton onPress={onLogout} title="Cerrar sesión" variant="danger" />
    </Page>
  );
}

function ProfileRow({ label, value }) {
  return (
    <Text style={styles.row}>
      <Text style={styles.rowLabel}>{label}: </Text>
      {value}
    </Text>
  );
}

const styles = StyleSheet.create({
  sectionTitle: { color: colors.ink, fontSize: 17, fontWeight: "800" },
  row: { color: colors.ink, fontSize: 15, lineHeight: 24 },
  rowLabel: { color: colors.muted, fontWeight: "600" },
});
