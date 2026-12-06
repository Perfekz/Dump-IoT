# Panel administrativo

Panel web en React 18 y Vite para administrar Dump-IoT: categorías de
material y sus puntos, premios, usuarios, historiales de reciclaje y canjes,
eventos de la máquina y sesiones activas (con liberación manual).

```text
web-admin/src/
├── App.jsx          Inicio de sesión y navegación
├── pages/           Páginas de administración
├── components/      Tabla de datos reutilizable
└── services/api.js  Cliente de la API
```

## Ejecución

Con Docker, desde la raíz del repositorio:

```bash
docker compose up -d --build web-admin
```

Abre <http://localhost:5173> e inicia sesión con el administrador creado con
`python -m app.bootstrap_admin` (ver [api/](../api/README.md)).

Sin Docker:

```bash
cd web-admin
npm ci
npm run dev
```

La URL de la API se configura con `VITE_API_URL`. Más detalles en la
[guía de ejecución local](../docs/guias/ejecucion-local.md).
