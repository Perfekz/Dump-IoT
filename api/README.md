# API de Dump-IoT

Servidor Fog del proyecto: recibe las capturas del ESP32, clasifica el
material, decide si se acepta, gestiona las sesiones de la máquina y lleva los
puntos y premios de los usuarios.

- **Stack:** Python 3.12, FastAPI, SQLAlchemy, Alembic, PostgreSQL 16.
- **Visión:** clasificador YOLO11n-cls de [`vision/`](../vision/README.md) y
  detector OpenCV de cabina vacía en `app/vision/cabin/`
  ([documentación](../docs/vision/cabin-detection.md)).
- **Swagger:** <http://localhost:8000/docs> con la API en marcha.

## Estructura

```text
api/
├── app/
│   ├── routers/        Endpoints HTTP
│   ├── services/       Lógica de negocio (sesiones, aceptación, puntos)
│   ├── models/         Modelos SQLAlchemy
│   ├── schemas/        Esquemas Pydantic
│   ├── dependencies/   Autenticación de usuarios, máquinas y sesiones anónimas
│   └── vision/         Proveedor YOLO y detector de cabina (cabin/)
├── alembic/versions/   Migraciones de la base de datos
├── tests/              Pruebas unitarias (SQLite en memoria)
└── integration_tests/  Pruebas contra PostgreSQL
```

## Ejecución

Desde la raíz del repositorio, con Docker:

```bash
docker compose up -d --build db api
docker compose exec api python -m alembic upgrade head
docker compose exec api python -m app.bootstrap_admin
```

`JWT_SECRET_KEY` debe tener al menos 32 caracteres. El registro público solo
crea cuentas de cliente; el primer administrador se crea con
`app.bootstrap_admin`. Las variables disponibles están en
[`.env.example`](../.env.example).

## Endpoints

Todas las rutas están bajo `/api/v1`. Las protegidas usan
`Authorization: Bearer <token>`; las de la máquina usan `X-Machine-Key`.

| Área | Rutas |
|---|---|
| Autenticación | `POST /auth/register`, `POST /auth/token`, `POST /auth/password` |
| Usuarios | `GET/PATCH /users/me`, `GET /admin/users`, `GET /admin/users/{user_id}` |
| Categorías | `GET/POST /categories`, `PATCH /categories/{category_id}` |
| Sesión QR | `POST /machine-sessions`, `GET /machine-sessions/current`, `POST /machine-sessions/{session_id}/finish` |
| Sesión anónima | `POST /anonymous-sessions` y, bajo `/anonymous-sessions/{id}/machine-sessions`: crear, `current`, `current/summary`, `{session_id}/finish` |
| Revisión del material | `POST /classifications/pending`, `GET /classifications/pending/{pending_id}` y `…/current/pending-object` (consultar, imagen, `review`) para sesiones QR y anónimas |
| Máquina (ESP32) | `GET /machines/{machine_id}/session-state`, `POST /machines/{machine_id}/chamber-image`, `POST /machines/{machine_id}/chamber-state` |
| Clasificación directa | `POST /classifications` (inferencia y decisión, sin puntos) |
| Reciclaje | `POST /recycling/transactions`, `GET /me/recycling-history`, `GET /admin/recycling-history` |
| Premios | `GET /prizes`, `GET/POST /admin/prizes`, `PATCH /admin/prizes/{prize_id}`, `POST /me/redemptions/{prize_id}` |
| Historiales | `GET /me/reward-history`, `GET /admin/reward-history`, `GET /admin/machine-history` |
| Administración de máquinas | `GET /admin/machine-sessions`, `POST /admin/machine-sessions/{session_id}/release` |

Notas:

- Al finalizar una sesión se exige una cabina vacía confirmada por cámara en
  los últimos 15 s y ningún objeto pendiente de revisión. Solo los objetos
  aceptados generan puntos, según la categoría.
- `POST /classifications` persiste el evento y la decisión, pero no crea
  transacciones ni otorga puntos.
- El historial de máquina solo guarda eventos con inferencia completada; no
  almacena imágenes.

El detalle de cada petición y sus errores está en los contratos de
[firmware](../docs/contratos/firmware-api-contract.md) y de
[clasificación Fog](../docs/contratos/fog-api-contract.md).

## Migraciones

```bash
cd api
alembic upgrade head
alembic revision --autogenerate -m "describe migration"
```

`alembic-utils` está registrado para versionar funciones, vistas y otros
objetos reemplazables de PostgreSQL.

| Revisión | Cambio |
|---|---|
| `20261121_0001_initial_er_schema` | Tablas del diagrama ER: usuarios, sesiones anónimas, categorías, historial y detalle de transacción |
| `20261128_0002_rewards_and_machine_events` | Premios, canjes, eventos de clasificación idempotentes y restricción de saldo |
| `20261203_0003_classification_decision` | Decisión de aceptación persistida en los eventos |
| `20261203_0004_qr_sessions_and_class_corrections` | Sesiones de máquina por QR y correcciones de clase |
| `20261203_0005_temporary_human_review` | Revisión humana temporal |
| `20261204_0006_machine_chamber_state` | Estado de la cabina reportado por la máquina |
| `20261204_0007_seed_material_categories` | Categorías estándar con puntos iniciales: botella plástica 10, lata 15, cartón 0, vidrio 0 |
| `20261205_0008_anonymous_machine_sessions` | Sesiones de máquina anónimas |

Los puntos se editan desde el panel administrativo. Los límites de peso de las
categorías y los rangos del módulo de aceptación son provisionales y deben
ajustarse tras las pruebas físicas.

## Pruebas

```bash
cd api
python -m pytest -q tests
```

Las pruebas de integración usan una base PostgreSQL aparte:

```bash
docker compose -f docker-compose.integration.yml up --build --abort-on-container-exit
```
