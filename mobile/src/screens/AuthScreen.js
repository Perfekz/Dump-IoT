import React, { useState } from "react";
import { KeyboardAvoidingView, Platform, StyleSheet, Text, View } from "react-native";
import { AppButton, Card, Field, Notice, Page } from "../components/Shared";
import { registerUser, signIn } from "../services/api";
import { colors } from "../theme";

export default function AuthScreen({ onAuthenticated, onContinueAsGuest, message, initialRegistering = false }) {
  const [registering, setRegistering] = useState(initialRegistering);
  const [nombre, setNombre] = useState("");
  const [correo, setCorreo] = useState("");
  const [contrasena, setContrasena] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function submit() {
    setError("");
    setLoading(true);
    try {
      if (registering) {
        await registerUser({ nombre: nombre.trim(), correo: correo.trim(), contrasena });
      }
      const session = await signIn(correo.trim(), contrasena);
      await onAuthenticated(session.access_token);
    } catch (requestError) {
      setError(requestError.message || "No se pudo completar la solicitud.");
    } finally {
      setLoading(false);
    }
  }

  async function continueAsGuest() {
    setError("");
    setLoading(true);
    try {
      await onContinueAsGuest();
    } catch (requestError) {
      setError(requestError.message || "No se pudo iniciar una sesión anónima.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={styles.flex}>
      <Page>
        <View style={styles.brand}>
          <View style={styles.logo}><Text style={styles.logoText}>D</Text></View>
          <Text style={styles.brandName}>Dump-IoT</Text>
          <Text style={styles.tagline}>Recicla. Suma. Repite.</Text>
        </View>
        <Card style={styles.card}>
          <Text style={styles.title}>{registering ? "Crea tu cuenta" : "Inicia sesión"}</Text>
          <Text style={styles.subtitle}>
            {registering ? "Regístrate como usuario para consultar tus puntos." : "Accede a tu cuenta de usuario desde el celular."}
          </Text>
          {message ? <Notice>{message}</Notice> : null}
          {error ? <Notice>{error}</Notice> : null}
          {registering ? (
            <Field
              autoCapitalize="words"
              label="Nombre"
              onChangeText={setNombre}
              placeholder="Tu nombre"
              value={nombre}
            />
          ) : null}
          <Field
            keyboardType="email-address"
            label="Correo electrónico"
            onChangeText={setCorreo}
            placeholder="nombre@correo.com"
            value={correo}
          />
          <Field
            label="Contraseña"
            onChangeText={setContrasena}
            placeholder={registering ? "Al menos 8 caracteres" : "Tu contraseña"}
            secureTextEntry
            value={contrasena}
          />
          <AppButton
            disabled={!correo.trim() || !contrasena || (registering && (!nombre.trim() || contrasena.length < 8))}
            loading={loading}
            onPress={submit}
            title={registering ? "Crear cuenta" : "Iniciar sesión"}
          />
          <AppButton
            onPress={() => {
              setRegistering((current) => !current);
              setError("");
            }}
            title={registering ? "Ya tengo una cuenta" : "Crear cuenta nueva"}
            variant="secondary"
          />
          <AppButton
            loading={loading}
            onPress={continueAsGuest}
            title="Continuar como invitado"
            variant="secondary"
          />
          <Text style={styles.footnote}>
            Los puntos y canjes son exclusivos para cuentas registradas. El acceso invitado permite continuar sin cuenta.
          </Text>
        </Card>
      </Page>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  brand: { alignItems: "center", gap: 7, paddingBottom: 8, paddingTop: 28 },
  logo: { alignItems: "center", backgroundColor: colors.green, borderRadius: 22, height: 58, justifyContent: "center", width: 58 },
  logoText: { color: colors.surface, fontSize: 32, fontWeight: "900" },
  brandName: { color: colors.ink, fontSize: 27, fontWeight: "900" },
  tagline: { color: colors.muted, fontSize: 14 },
  card: { marginTop: 4 },
  title: { color: colors.ink, fontSize: 22, fontWeight: "800" },
  subtitle: { color: colors.muted, fontSize: 14, lineHeight: 20 },
  footnote: { color: colors.muted, fontSize: 12, lineHeight: 17, textAlign: "center" },
});
