import { useEffect, useState } from "react";

import {
  CategoriesPage,
  DashboardPage,
  MachineHistoryPage,
  PrizesPage,
  RecyclingHistoryPage,
  RewardHistoryPage,
  UsersPage,
} from "./pages/AdminPages";
import { apiRequest, getAccessToken, login, setAccessToken } from "./services/api";
import "./styles.css";

const navigation = [
  { id: "overview", label: "Resumen", icon: "⌂", group: "GENERAL" },
  { id: "users", label: "Usuarios", icon: "♙", group: "GESTIÓN" },
  { id: "categories", label: "Categorías y puntos", icon: "◈", group: "GESTIÓN" },
  { id: "prizes", label: "Premios", icon: "✦", group: "GESTIÓN" },
  { id: "recycling", label: "Historial de reciclaje", icon: "↻", group: "ACTIVIDAD" },
  { id: "redemptions", label: "Canjes", icon: "◇", group: "ACTIVIDAD" },
  { id: "machines", label: "Historial de máquina", icon: "▣", group: "ACTIVIDAD" },
];

const pageTitles = {
  overview: "Resumen",
  users: "Usuarios",
  categories: "Categorías y puntos",
  prizes: "Premios",
  recycling: "Historial de reciclaje",
  redemptions: "Historial de canjes",
  machines: "Historial de máquina",
};

function LoginPage({ onLogin, notice, initialError }) {
  const [correo, setCorreo] = useState("");
  const [contrasena, setContrasena] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await onLogin(correo.trim(), contrasena);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-layout">
      <section className="login-brand">
        <div className="brand-lockup"><span className="brand-mark">D</span><span>Dump-IoT</span></div>
        <div className="login-pitch">
          <span className="eyebrow">PANEL DE CONTROL</span>
          <h1>Gestiona el reciclaje, con impacto.</h1>
          <p>Administra usuarios, recompensas y la actividad de tus máquinas desde un solo lugar.</p>
        </div>
        <div className="login-footnote">Plataforma de reciclaje inteligente</div>
      </section>
      <section className="login-form-wrap">
        <form className="login-card" onSubmit={handleSubmit}>
          <div className="login-icon">↗</div>
          <span className="eyebrow">BIENVENIDO DE NUEVO</span>
          <h2>Iniciar sesión</h2>
          <p>Usa las credenciales de tu cuenta de administrador.</p>
          {notice && <div className="alert alert-info" role="status">{notice}</div>}
          {initialError && <div className="alert alert-error" role="alert">{initialError}</div>}
          {error && <div className="alert alert-error" role="alert">{error}</div>}
          <label className="field">
            <span>Correo electrónico</span>
            <input
              type="email"
              autoComplete="username"
              value={correo}
              onChange={(event) => setCorreo(event.target.value)}
              placeholder="admin@dump-iot.com"
              required
            />
          </label>
          <label className="field">
            <span>Contraseña</span>
            <input
              type="password"
              autoComplete="current-password"
              value={contrasena}
              onChange={(event) => setContrasena(event.target.value)}
              placeholder="Tu contraseña"
              required
            />
          </label>
          <button className="button button-primary button-wide" type="submit" disabled={submitting}>
            {submitting ? "Verificando…" : "Entrar al panel"}
          </button>
          <div className="setup-help">
            <strong>¿Todavía no existe un administrador?</strong>
            <p>El panel no permite registrar administradores públicamente. Desde la carpeta del proyecto ejecuta:</p>
            <code>cd api<br />python -m app.bootstrap_admin</code>
            <small>El asistente pedirá nombre, correo y contraseña. El registro público crea cuentas de cliente, no administradores.</small>
          </div>
          <div className="login-secure"><span>●</span> Acceso protegido para administradores</div>
        </form>
      </section>
    </main>
  );
}

function AppShell({ user, onLogout }) {
  const [activePage, setActivePage] = useState("overview");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const groups = [...new Set(navigation.map((item) => item.group))];
  const pageProps = { user };

  function renderPage() {
    switch (activePage) {
      case "users": return <UsersPage {...pageProps} />;
      case "categories": return <CategoriesPage {...pageProps} />;
      case "prizes": return <PrizesPage {...pageProps} />;
      case "recycling": return <RecyclingHistoryPage {...pageProps} />;
      case "redemptions": return <RewardHistoryPage {...pageProps} />;
      case "machines": return <MachineHistoryPage {...pageProps} />;
      default: return <DashboardPage onNavigate={setActivePage} user={user} />;
    }
  }

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? "sidebar-open" : ""}`}>
        <div className="brand-lockup sidebar-brand"><span className="brand-mark">D</span><span>Dump-IoT</span></div>
        <div className="workspace-label">ADMINISTRACIÓN <span className="workspace-dot" /></div>
        <nav className="side-nav" aria-label="Navegación principal">
          {groups.map((group) => (
            <div className="nav-group" key={group}>
              <span className="nav-group-title">{group}</span>
              {navigation.filter((item) => item.group === group).map((item) => (
                <button
                  type="button"
                  className={`nav-item ${activePage === item.id ? "nav-item-active" : ""}`}
                  key={item.id}
                  onClick={() => { setActivePage(item.id); setSidebarOpen(false); }}
                >
                  <span className="nav-icon">{item.icon}</span>
                  <span>{item.label}</span>
                  {activePage === item.id && <span className="nav-active-mark" />}
                </button>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-status"><span className="status-dot" /> Panel conectado</div>
          <div className="sidebar-user">
            <span className="avatar">{user.nombre?.trim().charAt(0).toUpperCase() || "A"}</span>
            <span className="sidebar-user-info"><strong>{user.nombre}</strong><small>Administrador</small></span>
            <button type="button" className="icon-button logout-button" onClick={onLogout} aria-label="Cerrar sesión" title="Cerrar sesión">↗</button>
          </div>
        </div>
      </aside>
      {sidebarOpen && <button className="sidebar-scrim" onClick={() => setSidebarOpen(false)} aria-label="Cerrar menú" />}
      <main className="main-area">
        <header className="topbar">
          <button type="button" className="menu-toggle" onClick={() => setSidebarOpen(true)} aria-label="Abrir menú">☰</button>
          <div className="breadcrumb"><span>Panel</span><span className="breadcrumb-divider">/</span><strong>{pageTitles[activePage]}</strong></div>
          <div className="topbar-meta"><span className="live-indicator" /> Sistema activo</div>
        </header>
        <div className="page-content">{renderPage()}</div>
        <footer className="app-footer">Dump-IoT <span>·</span> Panel de administración</footer>
      </main>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [sessionError, setSessionError] = useState("");
  const [sessionNotice, setSessionNotice] = useState("");

  useEffect(() => {
    const handleExpiredSession = () => {
      setUser(null);
      setSessionNotice("Tu sesión expiró. Inicia sesión de nuevo para continuar.");
    };
    window.addEventListener("dump-iot:session-expired", handleExpiredSession);
    const token = getAccessToken();
    if (!token) {
      setCheckingSession(false);
    } else {
      apiRequest("/users/me")
        .then((profile) => {
          if (profile.rol !== "admin") {
            setAccessToken(null);
            setSessionError("Esta cuenta no tiene permisos de administrador.");
            return;
          }
          setUser(profile);
        })
        .catch((error) => {
          if (error.status === 401) {
            setAccessToken(null);
          } else {
            setSessionError(error.message);
          }
        })
        .finally(() => setCheckingSession(false));
    }
    return () => window.removeEventListener("dump-iot:session-expired", handleExpiredSession);
  }, []);

  async function handleLogin(correo, contrasena) {
    const token = await login(correo, contrasena);
    setAccessToken(token);
    try {
      const profile = await apiRequest("/users/me");
      if (profile.rol !== "admin") {
        throw new Error("La cuenta inició sesión, pero no tiene permisos de administrador.");
      }
      setUser(profile);
      setSessionError("");
      setSessionNotice("");
    } catch (error) {
      setAccessToken(null);
      throw error;
    }
  }

  function handleLogout() {
    setAccessToken(null);
    setUser(null);
  }

  if (checkingSession) {
    return <div className="startup-screen"><span className="startup-mark">D</span><span>Preparando el panel…</span></div>;
  }
  return user
    ? <AppShell user={user} onLogout={handleLogout} />
    : <LoginPage onLogin={handleLogin} notice={sessionNotice} initialError={sessionError} />;
}
