import { useEffect, useState } from "react";

import DataTable from "../components/DataTable";
import { apiRequest } from "../services/api";

const PAGE_SIZE = 50;

function PageHeading({ eyebrow = "DUMP-IOT", title, description, action }) {
  return (
    <div className="page-heading">
      <div>
        <span className="eyebrow">{eyebrow}</span>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  );
}

function LoadingState() {
  return <div className="loading-state"><span className="spinner" /> Cargando información…</div>;
}

function ErrorState({ message, onRetry }) {
  return (
    <div className="alert alert-error data-error" role="alert">
      <span>{message}</span>
      {onRetry && <button className="button button-small button-quiet" onClick={onRetry}>Reintentar</button>}
    </div>
  );
}

function MetricCard({ label, value, note, icon, tone = "green" }) {
  return (
    <article className={`metric-card metric-${tone}`}>
      <div className="metric-top"><span>{label}</span><span className="metric-icon">{icon}</span></div>
      <strong>{value}</strong>
      <small>{note}</small>
    </article>
  );
}

function dateTime(value) {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? "—" : parsed.toLocaleString("es-MX", { dateStyle: "medium", timeStyle: "short" });
}

function NumberValue({ value, suffix = "" }) {
  if (value === null || value === undefined || value === "") return <>—</>;
  return <>{Number(value).toLocaleString("es-MX")}{suffix}</>;
}

export function DashboardPage({ onNavigate, user }) {
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    Promise.all([
      apiRequest("/admin/users", { query: { limit: 100, offset: 0 } }),
      apiRequest("/categories"),
      apiRequest("/admin/prizes"),
    ])
      .then(([users, categories, prizes]) => {
        if (active) setSummary({ users, categories, prizes });
      })
      .catch((requestError) => { if (active) setError(requestError.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [reload]);

  return (
    <>
      <PageHeading
        eyebrow="VISTA GENERAL"
        title="Resumen"
        description="Una mirada rápida al estado de la plataforma."
        action={<span className="date-chip">{new Date().toLocaleDateString("es-MX", { dateStyle: "long" })}</span>}
      />
      {error && <ErrorState message={error} onRetry={() => setReload((value) => value + 1)} />}
      {loading ? <LoadingState /> : summary && (
        <>
          <section className="metric-grid">
            <MetricCard label="Usuarios registrados" value={summary.users.length} note="Cuentas en la plataforma" icon="♙" />
            <MetricCard label="Categorías" value={summary.categories.length} note="Materiales configurados" icon="◈" tone="blue" />
            <MetricCard label="Premios activos" value={summary.prizes.filter((prize) => prize.activo).length} note={`${summary.prizes.length} en el catálogo`} icon="✦" tone="amber" />
            <MetricCard label="Puntos en circulación" value={summary.users.reduce((total, item) => total + (item.puntos_disponibles || 0), 0).toLocaleString("es-MX")} note="Saldo disponible de usuarios" icon="◎" tone="violet" />
          </section>
          <section className="dashboard-lower">
            <article className="welcome-card">
              <div className="welcome-orbit orbit-one" /><div className="welcome-orbit orbit-two" />
              <div className="welcome-copy">
                <span className="eyebrow">TODO EN ORDEN</span>
                <h2>¡Bienvenido, {user.nombre}!</h2>
                <p>Desde aquí puedes gestionar los recursos y consultar la actividad reciente de Dump-IoT.</p>
              </div>
              <div className="welcome-graphic"><span>♻</span><i /><i /><i /></div>
            </article>
            <article className="quick-card">
              <div className="section-title"><div><span className="eyebrow">ACCESO RÁPIDO</span><h2>¿Qué necesitas hacer?</h2></div></div>
              <div className="quick-links">
                <button onClick={() => onNavigate("categories")}><span className="quick-icon quick-green">◈</span><span><strong>Configurar puntos</strong><small>Gestiona materiales y valores</small></span><b>→</b></button>
                <button onClick={() => onNavigate("prizes")}><span className="quick-icon quick-amber">✦</span><span><strong>Administrar premios</strong><small>Actualiza el catálogo de canjes</small></span><b>→</b></button>
                <button onClick={() => onNavigate("recycling")}><span className="quick-icon quick-blue">↻</span><span><strong>Ver actividad</strong><small>Consulta el historial de reciclaje</small></span><b>→</b></button>
              </div>
            </article>
          </section>
          <section className="surface-card dashboard-note">
            <span className="note-icon">i</span>
            <span><strong>Nota de integración</strong><small>Los registros mostrados dependen de la conexión con la API. La aceptación de objetos y la asignación de puntos siguen sujetas al flujo de backend documentado.</small></span>
          </section>
        </>
      )}
    </>
  );
}

export function UsersPage() {
  const [users, setUsers] = useState([]);
  const [search, setSearch] = useState("");
  const [activeTab, setActiveTab] = useState("machine-users");
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    apiRequest("/admin/users", { query: { limit: 100, offset } })
      .then((result) => {
        if (!active) return;
        setUsers((current) => offset === 0 ? result : [...current, ...result]);
        setHasMore(result.length === 100);
      })
      .catch((requestError) => { if (active) setError(requestError.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [offset, reload]);

  const administrators = users.filter((user) => user.rol === "admin");
  const machineUsers = users.filter((user) => user.rol !== "admin");
  const currentUsers = activeTab === "admins" ? administrators : machineUsers;
  const filteredUsers = currentUsers.filter((user) =>
    `${user.nombre} ${user.correo} ${user.id_usuario}`.toLowerCase().includes(search.toLowerCase()),
  );
  const personColumn = [
    { key: "person", label: "Usuario", render: (user) => <div className="person-cell"><span className="avatar avatar-soft">{user.nombre?.charAt(0).toUpperCase()}</span><span><strong>{user.nombre}</strong><small>{user.correo}</small></span></div> },
    { key: "id_usuario", label: "ID" },
  ];
  const columns = activeTab === "admins"
    ? [
      ...personColumn,
      { key: "rol", label: "Tipo de cuenta", render: () => <span className="role-pill role-admin">Administrador</span> },
      { key: "fecha_registro", label: "Registro", render: (user) => dateTime(user.fecha_registro) },
    ]
    : [
      ...personColumn,
      { key: "rol", label: "Tipo de cuenta", render: (user) => <span className="role-pill">{user.rol}</span> },
    { key: "puntos_disponibles", label: "Puntos disponibles", render: (user) => <strong className="points-value"><NumberValue value={user.puntos_disponibles} /></strong> },
    { key: "puntos_acumulados", label: "Puntos acumulados", render: (user) => <NumberValue value={user.puntos_acumulados} /> },
    { key: "fecha_registro", label: "Registro", render: (user) => dateTime(user.fecha_registro) },
    ];

  function reloadUsers() {
    setUsers([]);
    setOffset(0);
    setReload((value) => value + 1);
  }

  return (
    <>
      <PageHeading eyebrow="GESTIÓN DE CUENTAS" title="Usuarios" description="Consulta por separado las cuentas de administración y los usuarios de las máquinas." />
      <div className="directory-tabs" role="tablist" aria-label="Tipo de cuenta">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "machine-users"}
          className={`directory-tab ${activeTab === "machine-users" ? "directory-tab-active" : ""}`}
          onClick={() => { setActiveTab("machine-users"); setSearch(""); }}
        >
          Usuarios de máquinas <span className="tab-count">{machineUsers.length}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "admins"}
          className={`directory-tab ${activeTab === "admins" ? "directory-tab-active" : ""}`}
          onClick={() => { setActiveTab("admins"); setSearch(""); }}
        >
          Administradores <span className="tab-count">{administrators.length}</span>
        </button>
      </div>
      {activeTab === "admins" && (
        <section className="surface-card admin-setup-card">
          <div className="admin-setup-icon">＋</div>
          <div className="admin-setup-copy">
            <span className="eyebrow">ALTA DE ADMINISTRADORES</span>
            <h2>Crear otro administrador</h2>
            <p>El backend actual no permite altas administrativas desde el navegador. Para mantener los permisos protegidos, crea la cuenta desde el entorno del servidor:</p>
            <code>cd api<br />python -m app.bootstrap_admin</code>
            <small>El asistente solicita nombre, correo y contraseña. La cuenta aparecerá en esta lista después de actualizarla.</small>
          </div>
        </section>
      )}
      <section className="surface-card">
        <div className="table-toolbar">
          <div className="toolbar-copy"><strong>{activeTab === "admins" ? "Administradores" : "Usuarios de máquinas"}</strong><span>{currentUsers.length} registros cargados</span></div>
          <label className="search-field"><span>⌕</span><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Buscar usuario o correo" /></label>
        </div>
        {error && <ErrorState message={error} onRetry={reloadUsers} />}
        {loading && users.length === 0 ? <LoadingState /> : (
          <DataTable columns={columns} rows={filteredUsers} rowKey={(user) => user.id_usuario} emptyMessage={activeTab === "admins" ? "No se encontraron administradores en los registros cargados." : "No se encontraron usuarios de máquinas."} />
        )}
        {loading && users.length > 0 && <div className="inline-loading">Actualizando registros…</div>}
        {!loading && hasMore && !search && (
          <div className="table-footer"><span>Mostrando {users.length} registros cargados</span><button className="button button-secondary" onClick={() => setOffset((value) => value + 100)}>Cargar más</button></div>
        )}
      </section>
    </>
  );
}

const emptyCategory = { nombre_categoria: "", peso_minimo: "", peso_maximo: "", puntos_otorgados: "" };

function gramsToKilograms(value) {
  return Number((Number(value) / 1000).toFixed(3));
}

function kilogramsToGrams(value) {
  return value === null || value === undefined ? "" : Number(value) * 1000;
}

function categoryPayload(form) {
  return {
    nombre_categoria: form.nombre_categoria.trim(),
    peso_minimo: form.peso_minimo === "" ? null : gramsToKilograms(form.peso_minimo),
    peso_maximo: form.peso_maximo === "" ? null : gramsToKilograms(form.peso_maximo),
    puntos_otorgados: Number(form.puntos_otorgados),
  };
}

export function CategoriesPage() {
  const [categories, setCategories] = useState([]);
  const [form, setForm] = useState(null);
  const [editingId, setEditingId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiRequest("/categories")
      .then((result) => { if (active) setCategories(result); })
      .catch((requestError) => { if (active) setError(requestError.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [reload]);

  function startCreate() {
    setEditingId(null);
    setForm({ ...emptyCategory });
    setError("");
  }

  function startEdit(category) {
    setEditingId(category.id_categoria);
    setForm({
      nombre_categoria: category.nombre_categoria,
      peso_minimo: kilogramsToGrams(category.peso_minimo),
      peso_maximo: kilogramsToGrams(category.peso_maximo),
      puntos_otorgados: category.puntos_otorgados,
    });
    setError("");
  }

  async function saveCategory(event) {
    event.preventDefault();
    const payload = categoryPayload(form);
    if (!payload.nombre_categoria || !Number.isInteger(payload.puntos_otorgados) || payload.puntos_otorgados < 0) {
      setError("Indica un nombre y una cantidad válida de puntos.");
      return;
    }
    if ((payload.peso_minimo !== null && payload.peso_minimo < 0) ||
      (payload.peso_maximo !== null && payload.peso_maximo < 0) ||
      (payload.peso_minimo !== null && payload.peso_maximo !== null && payload.peso_minimo > payload.peso_maximo)) {
      setError("Revisa los pesos: deben ser positivos y el mínimo no puede superar al máximo.");
      return;
    }

    setSaving(true);
    setError("");
    try {
      if (editingId === null) {
        await apiRequest("/categories", { method: "POST", body: payload });
      } else {
        await apiRequest(`/categories/${editingId}`, { method: "PATCH", body: payload });
      }
      setForm(null);
      setReload((value) => value + 1);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  const columns = [
    { key: "nombre_categoria", label: "Categoría", render: (item) => <strong>{item.nombre_categoria}</strong> },
    { key: "peso_minimo", label: "Peso mínimo", render: (item) => <NumberValue value={kilogramsToGrams(item.peso_minimo)} suffix=" g" /> },
    { key: "peso_maximo", label: "Peso máximo", render: (item) => <NumberValue value={kilogramsToGrams(item.peso_maximo)} suffix=" g" /> },
    { key: "puntos_otorgados", label: "Puntos por objeto", render: (item) => <span className="points-value"><NumberValue value={item.puntos_otorgados} /> pts</span> },
    { key: "actions", label: "", render: (item) => <button className="button button-small button-quiet" onClick={() => startEdit(item)}>Editar</button> },
  ];

  return (
    <>
      <PageHeading
        eyebrow="REGLAS DE RECICLAJE"
        title="Categorías y puntos"
        description="Configura los materiales aceptados, sus rangos de peso y los puntos otorgados."
        action={<button className="button button-primary" onClick={startCreate}><span>＋</span> Nueva categoría</button>}
      />
      {error && !form && <ErrorState message={error} onRetry={() => setReload((value) => value + 1)} />}
      {form && (
        <form className="surface-card editor-card" onSubmit={saveCategory}>
          <div className="section-title"><div><span className="eyebrow">{editingId === null ? "NUEVA REGLA" : "EDITAR REGLA"}</span><h2>{editingId === null ? "Crear categoría" : "Editar categoría"}</h2></div><button type="button" className="icon-button" onClick={() => setForm(null)} aria-label="Cerrar formulario">×</button></div>
          {error && <div className="alert alert-error" role="alert">{error}</div>}
          <div className="form-grid">
            <label className="field"><span>Nombre de categoría</span><input required maxLength={50} value={form.nombre_categoria} onChange={(event) => setForm({ ...form, nombre_categoria: event.target.value })} placeholder="Ej. Botella plástica" /></label>
            <label className="field"><span>Puntos otorgados</span><input type="number" min="0" step="1" required value={form.puntos_otorgados} onChange={(event) => setForm({ ...form, puntos_otorgados: event.target.value })} placeholder="0" /></label>
            <label className="field"><span>Peso mínimo (g) <small>Opcional</small></span><input type="number" min="0" step="1" value={form.peso_minimo} onChange={(event) => setForm({ ...form, peso_minimo: event.target.value })} placeholder="Sin mínimo" /></label>
            <label className="field"><span>Peso máximo (g) <small>Opcional</small></span><input type="number" min="0" step="1" value={form.peso_maximo} onChange={(event) => setForm({ ...form, peso_maximo: event.target.value })} placeholder="Sin máximo" /></label>
          </div>
          <div className="form-actions"><button type="button" className="button button-secondary" onClick={() => setForm(null)}>Cancelar</button><button className="button button-primary" disabled={saving}>{saving ? "Guardando…" : "Guardar categoría"}</button></div>
        </form>
      )}
      <section className="surface-card">
        <div className="table-toolbar"><div className="toolbar-copy"><strong>Materiales configurados</strong><span>{categories.length} categorías</span></div></div>
        {loading ? <LoadingState /> : <DataTable columns={columns} rows={categories} rowKey={(item) => item.id_categoria} emptyMessage="Aún no hay categorías configuradas." />}
      </section>
    </>
  );
}

const emptyPrize = { nombre_premio: "", descripcion: "", puntos_requeridos: "" };

export function PrizesPage() {
  const [prizes, setPrizes] = useState([]);
  const [form, setForm] = useState(null);
  const [editingId, setEditingId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    apiRequest("/admin/prizes")
      .then((result) => { if (active) setPrizes(result); })
      .catch((requestError) => { if (active) setError(requestError.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [reload]);

  function startCreate() {
    setEditingId(null);
    setForm({ ...emptyPrize });
    setError("");
  }

  function startEdit(prize) {
    setEditingId(prize.id_premio);
    setForm({
      nombre_premio: prize.nombre_premio,
      descripcion: prize.descripcion,
      puntos_requeridos: prize.puntos_requeridos,
    });
    setError("");
  }

  async function savePrize(event) {
    event.preventDefault();
    const payload = {
      nombre_premio: form.nombre_premio.trim(),
      descripcion: form.descripcion.trim(),
      puntos_requeridos: Number(form.puntos_requeridos),
    };
    if (!payload.nombre_premio || !payload.descripcion || !Number.isInteger(payload.puntos_requeridos) || payload.puntos_requeridos <= 0) {
      setError("Completa el nombre, la descripción y un costo válido en puntos.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      if (editingId === null) {
        await apiRequest("/admin/prizes", { method: "POST", body: payload });
      } else {
        await apiRequest(`/admin/prizes/${editingId}`, { method: "PATCH", body: payload });
      }
      setForm(null);
      setReload((value) => value + 1);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  async function togglePrize(prize) {
    setError("");
    try {
      await apiRequest(`/admin/prizes/${prize.id_premio}`, {
        method: "PATCH",
        body: { activo: !prize.activo },
      });
      setReload((value) => value + 1);
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  const columns = [
    { key: "premio", label: "Premio", render: (item) => <div className="prize-cell"><span className="prize-icon">✦</span><span><strong>{item.nombre_premio}</strong><small>{item.descripcion}</small></span></div> },
    { key: "puntos_requeridos", label: "Costo", render: (item) => <span className="points-value"><NumberValue value={item.puntos_requeridos} /> pts</span> },
    { key: "activo", label: "Estado", render: (item) => <span className={`status-pill ${item.activo ? "status-active" : "status-inactive"}`}><i />{item.activo ? "Activo" : "Inactivo"}</span> },
    { key: "actions", label: "", render: (item) => <div className="row-actions"><button className="button button-small button-quiet" onClick={() => startEdit(item)}>Editar</button><button className="button button-small button-quiet" onClick={() => togglePrize(item)}>{item.activo ? "Desactivar" : "Activar"}</button></div> },
  ];

  return (
    <>
      <PageHeading
        eyebrow="CATÁLOGO DE RECOMPENSAS"
        title="Premios"
        description="Administra las recompensas disponibles para canjear con puntos."
        action={<button className="button button-primary" onClick={startCreate}><span>＋</span> Nuevo premio</button>}
      />
      {error && !form && <ErrorState message={error} onRetry={() => setReload((value) => value + 1)} />}
      {form && (
        <form className="surface-card editor-card" onSubmit={savePrize}>
          <div className="section-title"><div><span className="eyebrow">{editingId === null ? "NUEVA RECOMPENSA" : "EDITAR RECOMPENSA"}</span><h2>{editingId === null ? "Crear premio" : "Editar premio"}</h2></div><button type="button" className="icon-button" onClick={() => setForm(null)} aria-label="Cerrar formulario">×</button></div>
          {error && <div className="alert alert-error" role="alert">{error}</div>}
          <div className="form-grid">
            <label className="field"><span>Nombre del premio</span><input required maxLength={120} value={form.nombre_premio} onChange={(event) => setForm({ ...form, nombre_premio: event.target.value })} placeholder="Ej. Vale de tienda" /></label>
            <label className="field"><span>Puntos requeridos</span><input required type="number" min="1" step="1" value={form.puntos_requeridos} onChange={(event) => setForm({ ...form, puntos_requeridos: event.target.value })} placeholder="0" /></label>
            <label className="field field-span"><span>Descripción</span><textarea required maxLength={4000} rows="3" value={form.descripcion} onChange={(event) => setForm({ ...form, descripcion: event.target.value })} placeholder="Describe qué incluye este premio." /></label>
          </div>
          <div className="form-actions"><button type="button" className="button button-secondary" onClick={() => setForm(null)}>Cancelar</button><button className="button button-primary" disabled={saving}>{saving ? "Guardando…" : "Guardar premio"}</button></div>
        </form>
      )}
      <section className="surface-card">
        <div className="table-toolbar"><div className="toolbar-copy"><strong>Catálogo de premios</strong><span>{prizes.length} premios</span></div></div>
        {loading ? <LoadingState /> : <DataTable columns={columns} rows={prizes} rowKey={(item) => item.id_premio} emptyMessage="Aún no hay premios en el catálogo." />}
      </section>
    </>
  );
}

function dateToIso(value, endOfDay = false) {
  if (!value) return undefined;
  const parsed = new Date(`${value}T${endOfDay ? "23:59:59.999" : "00:00:00"}`);
  return Number.isNaN(parsed.getTime()) ? undefined : parsed.toISOString();
}

function HistoryPage({ title, eyebrow, description, path, columns, filters = [], dateParam = true, reloadTrigger = 0, showHeading = true }) {
  const [filterValues, setFilterValues] = useState({});
  const [appliedFilters, setAppliedFilters] = useState({});
  const [rows, setRows] = useState([]);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    const query = { limit: PAGE_SIZE, offset };
    filters.forEach((filter) => {
      const value = appliedFilters[filter.name];
      if (value) query[filter.query] = filter.type === "date" ? dateToIso(value, filter.endOfDay) : value;
    });
    if (dateParam) {
      if (appliedFilters.desde) query.desde = dateToIso(appliedFilters.desde);
      if (appliedFilters.hasta) query.hasta = dateToIso(appliedFilters.hasta, true);
    }
    apiRequest(path, { query })
      .then((result) => {
        if (!active) return;
        setRows(result);
        setHasMore(result.length === PAGE_SIZE);
      })
      .catch((requestError) => { if (active) setError(requestError.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [path, offset, appliedFilters, reload, dateParam, filters, reloadTrigger]);

  function applyFilters(event) {
    event.preventDefault();
    setOffset(0);
    setAppliedFilters({ ...filterValues });
  }

  function clearFilters() {
    setFilterValues({});
    setOffset(0);
    setAppliedFilters({});
  }

  return (
    <>
      {showHeading && <PageHeading eyebrow={eyebrow} title={title} description={description} />}
      <section className="surface-card">
        <form className="filter-toolbar" onSubmit={applyFilters}>
          <div className="filter-fields">
            {dateParam && <>
              <label className="field compact-field"><span>Desde</span><input type="date" value={filterValues.desde || ""} onChange={(event) => setFilterValues({ ...filterValues, desde: event.target.value })} /></label>
              <label className="field compact-field"><span>Hasta</span><input type="date" value={filterValues.hasta || ""} onChange={(event) => setFilterValues({ ...filterValues, hasta: event.target.value })} /></label>
            </>}
            {filters.map((filter) => (
              <label className="field compact-field" key={filter.name}>
                <span>{filter.label}</span>
                <input
                  type={filter.inputType || "text"}
                  min={filter.inputType === "number" ? 1 : undefined}
                  value={filterValues[filter.name] || ""}
                  onChange={(event) => setFilterValues({ ...filterValues, [filter.name]: event.target.value })}
                  placeholder={filter.placeholder || ""}
                />
              </label>
            ))}
          </div>
          <div className="filter-actions"><button type="button" className="button button-quiet button-small" onClick={clearFilters}>Limpiar</button><button className="button button-primary button-small">Filtrar</button></div>
        </form>
        <div className="table-toolbar history-toolbar"><div className="toolbar-copy"><strong>Registros</strong><span>{rows.length} en esta página</span></div><button className="button button-quiet button-small" onClick={() => setReload((value) => value + 1)}>↻ Actualizar</button></div>
        {error && <ErrorState message={error} onRetry={() => setReload((value) => value + 1)} />}
        {loading ? <LoadingState /> : <DataTable columns={columns} rows={rows} rowKey={(row) => row.id_transaccion ?? row.id_recompensa ?? row.event_id} emptyMessage="No hay registros para los filtros seleccionados." />}
        <div className="table-footer">
          <span>{offset + (rows.length ? 1 : 0)}–{offset + rows.length}</span>
          <div className="pager-actions">
            <button className="button button-secondary button-small" disabled={offset === 0 || loading} onClick={() => setOffset((value) => Math.max(0, value - PAGE_SIZE))}>Anterior</button>
            <button className="button button-secondary button-small" disabled={!hasMore || loading} onClick={() => setOffset((value) => value + PAGE_SIZE)}>Siguiente</button>
          </div>
        </div>
      </section>
    </>
  );
}

const recyclingColumns = [
  { key: "id_transaccion", label: "Transacción", render: (row) => <span className="mono">#{row.id_transaccion}</span> },
  { key: "id_usuario", label: "Usuario", render: (row) => row.id_usuario ? `#${row.id_usuario}` : "Sesión anónima" },
  { key: "fecha_transaccion", label: "Fecha", render: (row) => dateTime(row.fecha_transaccion) },
  { key: "detalles", label: "Materiales", render: (row) => <div className="detail-list">{(row.detalles || []).map((detail) => <span key={`${row.id_transaccion}-${detail.id_categoria}`}>{detail.nombre_categoria} <small>×{detail.cantidad_categoria}</small></span>)}</div> },
  { key: "puntos_totales", label: "Puntos", render: (row) => <strong className="points-value">+<NumberValue value={row.puntos_totales} /></strong> },
];

export function RecyclingHistoryPage() {
  return (
    <HistoryPage
      eyebrow="ACTIVIDAD DE RECICLAJE"
      title="Historial de reciclaje"
      description="Consulta transacciones, materiales reciclados y puntos generados."
      path="/admin/recycling-history"
      columns={recyclingColumns}
      filters={[{ name: "usuario", query: "id_usuario", label: "ID de usuario", inputType: "number", placeholder: "Todos" }, { name: "categoria", query: "id_categoria", label: "ID de categoría", inputType: "number", placeholder: "Todas" }]}
    />
  );
}

const rewardColumns = [
  { key: "id_recompensa", label: "Canje", render: (row) => <span className="mono">#{row.id_recompensa}</span> },
  { key: "id_usuario", label: "Usuario", render: (row) => <span className="mono">#{row.id_usuario}</span> },
  { key: "nombre_premio", label: "Premio", render: (row) => <strong>{row.nombre_premio}</strong> },
  { key: "puntos_canjeados", label: "Puntos descontados", render: (row) => <span className="points-spent">−<NumberValue value={row.puntos_canjeados} /> pts</span> },
  { key: "fecha_canje", label: "Fecha de canje", render: (row) => dateTime(row.fecha_canje) },
];

export function RewardHistoryPage() {
  return (
    <HistoryPage
      eyebrow="ACTIVIDAD DE RECOMPENSAS"
      title="Historial de canjes"
      description="Revisa los premios canjeados, usuarios y puntos utilizados."
      path="/admin/reward-history"
      columns={rewardColumns}
      filters={[{ name: "usuario", query: "id_usuario", label: "ID de usuario", inputType: "number", placeholder: "Todos" }]}
    />
  );
}

function decisionLabel(decision) {
  if (!decision) return "Sin decisión";
  return decision.status || "Sin decisión";
}

const machineFilters = [{ name: "maquina", query: "machine_id", label: "ID de máquina", placeholder: "Todas" }];

function machineColumns() {
  return [
    { key: "event_id", label: "Evento", render: (row) => <span className="mono" title={row.event_id}>{String(row.event_id).slice(0, 8)}…</span> },
    { key: "machine_id", label: "Máquina", render: (row) => <span className="machine-tag">{row.machine_id}</span> },
    { key: "captured_at", label: "Captura", render: (row) => dateTime(row.captured_at) },
    { key: "weight_g", label: "Peso", render: (row) => <NumberValue value={row.weight_g} suffix=" g" /> },
    { key: "metal_detected", label: "Metal", render: (row) => row.metal_detected ? "Detectado" : "No detectado" },
    { key: "prediction", label: "Predicción original", render: (row) => <span>{row.prediction?.class_name || "—"}<small className="cell-subtext">{row.prediction?.confidence === undefined ? "" : `${(row.prediction.confidence * 100).toFixed(1)}% confianza`}</small></span> },
    { key: "decision", label: "Decisión original", render: (row) => <span className={`status-pill ${row.decision?.status === "ACCEPTED" ? "status-active" : row.decision?.status === "REJECTED" ? "status-inactive" : "status-pending"}`}><i />{decisionLabel(row.decision)}</span> },
    {
      key: "effective_decision",
      label: "Decisión efectiva",
      render: (row) => (
        <div>
          <span className={`status-pill ${row.effective_decision?.status === "ACCEPTED" ? "status-active" : row.effective_decision?.status === "REJECTED" ? "status-inactive" : "status-pending"}`}><i />{decisionLabel(row.effective_decision)}</span>
          {row.material_confirmado && (
            <small className="cell-subtext">
              Confirmado por Usuario #{row.id_usuario_revision} · {dateTime(row.fecha_revision)}
            </small>
          )}
          {row.corrections?.length > 0 && (
            <details className="audit-details">
              <summary>{row.corrections.length} ajuste(s) histórico(s)</summary>
              {row.corrections.map((correction) => (
                <p key={correction.id_correccion}><strong>{correction.material_corregido}</strong> · Admin #{correction.id_admin}<small>{correction.motivo}</small><small>{dateTime(correction.fecha_registro)}</small></p>
              ))}
            </details>
          )}
        </div>
      ),
    },
  ];
}

export function MachineHistoryPage() {
  const [reloadHistory, setReloadHistory] = useState(0);
  const [reloadSessions, setReloadSessions] = useState(0);
  const [activeSessions, setActiveSessions] = useState([]);
  const [sessionsLoading, setSessionsLoading] = useState(true);
  const [sessionsError, setSessionsError] = useState("");
  const [sessionToRelease, setSessionToRelease] = useState(null);
  const [releaseReason, setReleaseReason] = useState("");
  const [releasing, setReleasing] = useState(false);
  const [formError, setFormError] = useState("");
  const [feedback, setFeedback] = useState("");

  useEffect(() => {
    let active = true;
    setSessionsLoading(true);
    setSessionsError("");
    apiRequest("/admin/machine-sessions")
      .then((result) => { if (active) setActiveSessions(result); })
      .catch((requestError) => { if (active) setSessionsError(requestError.message); })
      .finally(() => { if (active) setSessionsLoading(false); });
    return () => { active = false; };
  }, [reloadSessions]);

  async function releaseSession(event) {
    event.preventDefault();
    if (releaseReason.trim().length < 8) {
      setFormError("Escribe un motivo de al menos 8 caracteres.");
      return;
    }
    setReleasing(true);
    setFormError("");
    try {
      const released = await apiRequest(`/admin/machine-sessions/${sessionToRelease.id_sesion_maquina}/release`, {
        method: "POST",
        body: { motivo: releaseReason.trim() },
      });
      setSessionToRelease(null);
      setReleaseReason("");
      setFeedback(released.estado === "FINISHED" ? "La sesión de máquina fue liberada." : "La sesión ya había expirado.");
      setReloadSessions((value) => value + 1);
    } catch (requestError) {
      setFormError(requestError.message);
    } finally {
      setReleasing(false);
    }
  }

  return (
    <>
      <PageHeading eyebrow="TELEMETRÍA DE MÁQUINAS" title="Historial de máquina" description="Consulta inferencias, sesiones QR y revisiones confirmadas desde el móvil." />
      {feedback && <div className="alert alert-info" role="status">{feedback}</div>}
      {sessionToRelease && (
        <form className="surface-card editor-card" onSubmit={releaseSession}>
          <div className="section-title"><div><span className="eyebrow">SESIÓN QR ACTIVA</span><h2>Liberar {sessionToRelease.machine_id}</h2></div><button type="button" className="icon-button" onClick={() => setSessionToRelease(null)} aria-label="Cerrar formulario">×</button></div>
          <label className="field"><span>Motivo (mínimo 8 caracteres)</span><textarea required minLength={8} maxLength={500} rows="3" value={releaseReason} onChange={(event) => setReleaseReason(event.target.value)} /></label>
          {formError && <ErrorState message={formError} />}
          <div className="form-actions"><button type="button" className="button button-secondary" onClick={() => setSessionToRelease(null)}>Cancelar</button><button className="button button-primary" disabled={releasing}>{releasing ? "Liberando…" : "Liberar sesión"}</button></div>
        </form>
      )}
      <section className="surface-card machine-sessions-card">
        <div className="table-toolbar"><div className="toolbar-copy"><strong>Sesiones QR activas</strong><span>{activeSessions.length} en uso</span></div><button className="button button-quiet button-small" onClick={() => setReloadSessions((value) => value + 1)}>↻ Actualizar</button></div>
        {sessionsError && <ErrorState message={sessionsError} onRetry={() => setReloadSessions((value) => value + 1)} />}
        {sessionsLoading ? <LoadingState /> : activeSessions.length === 0 ? <div className="table-empty">No hay sesiones QR activas.</div> : (
          <div className="active-session-list">{activeSessions.map((item) => (
            <article className="active-session-row" key={item.id_sesion_maquina}>
              <span><strong>{item.machine_id}</strong><small>Usuario #{item.id_usuario} · vence {dateTime(item.fecha_expiracion)}</small></span>
              <button className="button button-secondary button-small" onClick={() => { setSessionToRelease(item); setFormError(""); setFeedback(""); }}>Liberar sesión</button>
            </article>
          ))}</div>
        )}
      </section>
      <HistoryPage
        eyebrow="EVENTOS DE CLASIFICACIÓN"
        title="Eventos de clasificación"
        description="Compara la predicción original con la decisión final confirmada por el usuario."
        path="/admin/machine-history"
        columns={machineColumns()}
        filters={machineFilters}
        reloadTrigger={reloadHistory}
        showHeading={false}
      />
      <p className="machine-history-note">La revisión del móvil conserva la predicción del modelo y registra por separado el material confirmado antes de responder a la máquina. Los ajustes administrativos antiguos se mantienen solo como historial.</p>
    </>
  );
}
