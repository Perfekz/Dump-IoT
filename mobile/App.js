import React, { useCallback, useEffect, useState } from "react";
import {
  Linking,
  Modal,
  Pressable,
  SafeAreaView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import { AppButton, LoadingState } from "./src/components/Shared";
import AuthScreen from "./src/screens/AuthScreen";
import HistoryScreen from "./src/screens/HistoryScreen";
import HomeScreen from "./src/screens/HomeScreen";
import ProfileScreen from "./src/screens/ProfileScreen";
import RewardsScreen from "./src/screens/RewardsScreen";
import ScannerScreen from "./src/screens/ScannerScreen";
import { apiRequest, ApiError } from "./src/services/api";
import { parseMachineDeepLink } from "./src/services/machineSessions";
import { readToken, removeToken, writeToken } from "./src/services/tokenStorage";
import { colors } from "./src/theme";

const menuItems = [
  { id: "home", label: "Inicio", description: "Resumen de tu actividad" },
  { id: "history", label: "Historial", description: "Tus reciclajes" },
  { id: "rewards", label: "Mis puntos", description: "Recompensas y canjes" },
  { id: "scanner", label: "Escanear máquina", description: "Leer el código QR" },
  { id: "profile", label: "Mi perfil", description: "Datos de tu cuenta" },
];

export default function App() {
  const [session, setSession] = useState(null);
  const [ready, setReady] = useState(false);
  const [startupMessage, setStartupMessage] = useState("");
  const [pendingMachineId, setPendingMachineId] = useState(null);

  const handleMachineLink = useCallback((url) => {
    const machineId = parseMachineDeepLink(url);
    if (machineId) setPendingMachineId(machineId);
  }, []);

  useEffect(() => {
    let active = true;
    const subscription = Linking.addEventListener("url", ({ url }) => handleMachineLink(url));
    Linking.getInitialURL()
      .then((url) => { if (active && url) handleMachineLink(url); })
      .catch((error) => { if (active) setStartupMessage(`No se pudo abrir el enlace QR: ${error.message}`); });
    return () => {
      active = false;
      subscription.remove();
    };
  }, [handleMachineLink]);

  useEffect(() => {
    let active = true;

    async function restoreSession() {
      try {
        const token = await readToken();
        if (token) {
          try {
            const user = await apiRequest("/users/me", { token });
            if (user.rol !== "registrado") {
              await removeToken();
              if (active) setStartupMessage("La app móvil es para cuentas de usuario, no de administrador.");
            } else if (active) {
              setSession({ token, user });
            }
          } catch (error) {
            if (error instanceof ApiError && error.status === 401) {
              await removeToken();
              if (active) setStartupMessage("Tu sesión terminó. Inicia sesión de nuevo.");
            } else if (active) {
              setStartupMessage(`No pudimos verificar tu sesión: ${error.message}`);
            }
          }
        }
      } catch (error) {
        if (active) setStartupMessage(`No se pudo recuperar la sesión: ${error.message}`);
      } finally {
        if (active) setReady(true);
      }
    }

    restoreSession();
    return () => { active = false; };
  }, []);

  const handleAuthenticated = useCallback(async (token) => {
    const user = await apiRequest("/users/me", { token });
    if (user.rol !== "registrado") {
      await removeToken();
      throw new Error("Esta app es para cuentas de usuario. Usa una cuenta normal para iniciar sesión.");
    }
    await writeToken(token);
    setStartupMessage("");
    setSession({ token, user });
  }, []);

  const updateUser = useCallback((user) => {
    setSession((current) => current ? { ...current, user } : current);
  }, []);

  const logout = useCallback(async () => {
    let message = "";
    try {
      await removeToken();
    } catch (error) {
      message = `No se pudo borrar la sesión guardada: ${error.message}`;
    }
    setSession(null);
    setStartupMessage(message);
  }, []);

  const clearPendingMachineLink = useCallback(() => setPendingMachineId(null), []);

  if (!ready) {
    return (
      <SafeAreaView style={styles.root}>
        <StatusBar style="dark" />
        <LoadingState label="Preparando Dump-IoT..." />
      </SafeAreaView>
    );
  }

  if (!session) {
    return (
      <SafeAreaView style={styles.root}>
        <StatusBar style="dark" />
        <AuthScreen message={startupMessage} onAuthenticated={handleAuthenticated} />
      </SafeAreaView>
    );
  }

  return (
    <AppShell
      initialMachineId={pendingMachineId}
      onLogout={logout}
      onMachineLinkHandled={clearPendingMachineLink}
      onUserUpdated={updateUser}
      session={session}
    />
  );
}

function AppShell({ session, onUserUpdated, onLogout, initialMachineId, onMachineLinkHandled }) {
  const [screen, setScreen] = useState(initialMachineId ? "scanner" : "home");
  const [menuOpen, setMenuOpen] = useState(false);
  const activeItem = menuItems.find((item) => item.id === screen) || menuItems[0];

  useEffect(() => {
    if (initialMachineId) setScreen("scanner");
  }, [initialMachineId]);

  function navigate(nextScreen) {
    setScreen(nextScreen);
    setMenuOpen(false);
  }

  return (
    <SafeAreaView style={styles.root}>
      <StatusBar style="dark" />
      <View style={styles.header}>
        <Pressable
          accessibilityLabel="Abrir menú"
          accessibilityRole="button"
          onPress={() => setMenuOpen(true)}
          style={styles.headerButton}
        >
          <Text style={styles.menuIcon}>☰</Text>
        </Pressable>
        <Text style={styles.brand}>Dump-IoT</Text>
        <Pressable
          accessibilityLabel="Abrir perfil"
          accessibilityRole="button"
          onPress={() => navigate("profile")}
          style={styles.avatar}
        >
          <Text style={styles.avatarText}>{session.user.nombre.slice(0, 1).toUpperCase()}</Text>
        </Pressable>
      </View>
      <View style={styles.content}>
        {screen === "home" ? (
          <HomeScreen
            onNavigate={navigate}
            onUserUpdated={onUserUpdated}
            token={session.token}
            user={session.user}
          />
        ) : null}
        {screen === "history" ? <HistoryScreen token={session.token} /> : null}
        {screen === "rewards" ? (
          <RewardsScreen onUserUpdated={onUserUpdated} token={session.token} user={session.user} />
        ) : null}
        {screen === "profile" ? (
          <ProfileScreen
            onLogout={onLogout}
            onUserUpdated={onUserUpdated}
            token={session.token}
            user={session.user}
          />
        ) : null}
        {screen === "scanner" ? (
          <ScannerScreen
            initialMachineId={initialMachineId}
            onMachineLinkHandled={onMachineLinkHandled}
            onUserUpdated={onUserUpdated}
            token={session.token}
          />
        ) : null}
      </View>
      <Modal
        animationType="fade"
        onRequestClose={() => setMenuOpen(false)}
        transparent
        visible={menuOpen}
      >
        <View style={styles.overlay}>
          <Pressable onPress={() => setMenuOpen(false)} style={StyleSheet.absoluteFill} />
          <View style={styles.drawer}>
            <View style={styles.drawerTop}>
              <View>
                <Text style={styles.drawerBrand}>Dump-IoT</Text>
                <Text style={styles.drawerUser}>{session.user.nombre}</Text>
              </View>
              <Pressable
                accessibilityLabel="Cerrar menú"
                onPress={() => setMenuOpen(false)}
                style={styles.closeButton}
              >
                <Text style={styles.closeText}>×</Text>
              </Pressable>
            </View>
            {menuItems.map((item) => (
              <Pressable
                key={item.id}
                onPress={() => navigate(item.id)}
                style={[styles.menuItem, screen === item.id && styles.menuItemSelected]}
              >
                <Text style={[styles.menuLabel, screen === item.id && styles.menuLabelSelected]}>
                  {item.label}
                </Text>
                <Text style={styles.menuDescription}>{item.description}</Text>
              </Pressable>
            ))}
            <AppButton onPress={onLogout} title="Cerrar sesión" variant="danger" />
            <Text style={styles.drawerFooter}>{activeItem.label}</Text>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { backgroundColor: colors.background, flex: 1 },
  header: {
    alignItems: "center",
    backgroundColor: colors.surface,
    borderBottomColor: colors.border,
    borderBottomWidth: 1,
    flexDirection: "row",
    height: 76,
    justifyContent: "space-between",
    paddingHorizontal: 16,
    paddingTop: 16,
  },
  headerButton: { alignItems: "center", height: 42, justifyContent: "center", width: 42 },
  menuIcon: { color: colors.ink, fontSize: 24, fontWeight: "700" },
  brand: { color: colors.greenDark, fontSize: 19, fontWeight: "900" },
  avatar: {
    alignItems: "center",
    backgroundColor: colors.greenSoft,
    borderRadius: 20,
    height: 38,
    justifyContent: "center",
    transform: [{ translateY: -16 }],
    width: 38,
  },
  avatarText: { color: colors.greenDark, fontSize: 16, fontWeight: "800" },
  content: { flex: 1 },
  overlay: { backgroundColor: "#0008", flex: 1, flexDirection: "row" },
  drawer: {
    backgroundColor: colors.surface,
    elevation: 8,
    gap: 8,
    maxWidth: 340,
    padding: 20,
    paddingTop: 32,
    shadowColor: "#000",
    shadowOffset: { width: 4, height: 0 },
    shadowOpacity: 0.18,
    shadowRadius: 14,
    width: "84%",
  },
  drawerTop: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", marginBottom: 10 },
  drawerBrand: { color: colors.greenDark, fontSize: 22, fontWeight: "900" },
  drawerUser: { color: colors.muted, fontSize: 14, marginTop: 3 },
  closeButton: { alignItems: "center", height: 38, justifyContent: "center", width: 38 },
  closeText: { color: colors.muted, fontSize: 30, lineHeight: 34 },
  menuItem: { borderRadius: 12, gap: 3, paddingHorizontal: 12, paddingVertical: 11 },
  menuItemSelected: { backgroundColor: colors.greenSoft },
  menuLabel: { color: colors.ink, fontSize: 15, fontWeight: "700" },
  menuLabelSelected: { color: colors.greenDark },
  menuDescription: { color: colors.muted, fontSize: 12 },
  drawerFooter: { color: colors.muted, fontSize: 11, marginTop: "auto", textAlign: "center" },
});
