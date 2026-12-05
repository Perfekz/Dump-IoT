# Dump-IoT

Repositorio monorepo para el sistema Dump-IoT. La solución está preparada para
ejecutar la base de datos, la API y el panel administrativo como servicios
independientes.

## Estructura

- `api/`: API FastAPI, migraciones Alembic y pruebas.
- `web-admin/`: panel administrativo React.
- `mobile/`: aplicación móvil React Native con Expo y JavaScript.
- `mobile/`, `firmware/`, `hardware/`, `vision/`: componentes del producto.
- `docs/`: documentación y diagramas.
- `docker-compose.yml`: servicios locales de PostgreSQL, API y web.
- [Contexto técnico, estado actual y pruebas funcionales](docs/contexto-del-proyecto.md).
- [Guía paso a paso para ejecutar el panel y la app móvil](GUIA_EJECUCION_LOCAL.md).
- [Guía de trabajo para Persona A (backend y datos)](docs/backend-persona-a.md).
- [Contrato de clasificación Fog](docs/fog-api-contract.md).
- [Contrato de integración para firmware](docs/firmware-api-contract.md).
- [Detección de cabina vacía con cámara](docs/cabin-detection.md).

## Ejecución con Docker Compose

1. Copia `.env.example` a `.env`, configura `JWT_SECRET_KEY` con al menos 32
   caracteres y usa `VITE_API_URL=http://api:8000` para el panel en Docker.
2. Ejecuta `docker compose up -d --build db api web-admin`.
3. Aplica las migraciones con `docker compose exec api python -m alembic upgrade head`.
4. Crea el administrador inicial con `docker compose exec api python -m app.bootstrap_admin`.
5. API: <http://localhost:8000/health>. Panel: <http://localhost:5173>.

Para todos los pasos, incluidos los de Expo Go y la conexión desde un teléfono,
consulta la [guía local de ejecución](GUIA_EJECUCION_LOCAL.md) o el
[contexto técnico completo](docs/contexto-del-proyecto.md).

## Endpoints del backend

Configura `JWT_SECRET_KEY` en `.env` con un valor aleatorio de al menos 32
caracteres. Después de aplicar las migraciones, crea el primer administrador
desde `api/` con `python -m app.bootstrap_admin`; el registro público solo crea
cuentas de cliente.

Rutas principales bajo `/api/v1`:

- `POST /auth/register`, `POST /auth/token`: alta e inicio de sesión.
- `GET/PATCH /users/me`, `GET /admin/users`: perfil y consulta administrativa.
- `GET/POST /categories`, `PATCH /categories/{id}`: lectura y gestión admin.
- `POST /anonymous-sessions`: crear una sesión anónima independiente; aún no
  implementa una sesión de usuario iniciada por QR ni reserva una máquina.
- `POST /machine-sessions`, `GET /machine-sessions/current` y
  `POST /machine-sessions/{id}/finish`: sesión QR autenticada; al finalizar,
  requiere cámara vacía reciente y sin revisiones pendientes; las
  clasificaciones aceptadas generan puntos según la categoría.
- `GET /machines/{machine_id}/session-state`,
  `POST /machines/{machine_id}/chamber-image` y
  `POST /machines/{machine_id}/chamber-state`: consulta del estado y reporte
  autenticado del ESP32. `EMPTY` se confirma con una foto que la API compara
  con las referencias de cabina vacía; `OCCUPIED` puede reportarse por JSON.
- `POST /classifications/pending` y las rutas
  `/machine-sessions/current/pending-object`: revisión temporal de capturas
  durante una sesión QR activa.
- `POST /classifications`: recibe imagen y metadatos, devuelve inferencia y
  decisión provisional; requiere clave de máquina cuando está configurada. El
  modelo de `integration/models/best.pt` se carga al iniciar la API. Este
  endpoint persiste el evento y la decisión, pero no crea transacciones ni
  otorga puntos.
- `GET /me/recycling-history`, `GET /admin/recycling-history`: historial propio
  o global con filtros.
- `GET /prizes`, `GET/POST/PATCH /admin/prizes`: catálogo y gestión de premios.
- `POST /me/redemptions/{id}`: canjear un premio y descontar puntos de forma
  atómica.
- `GET /me/reward-history`, `GET /admin/reward-history`: historial de canjes.
- `GET /admin/machine-history`: historial de inferencias y decisiones, solo
  administrador.

Los endpoints protegidos usan `Authorization: Bearer <token>`. El historial de
máquina solo contiene eventos con inferencia completada; no almacena imágenes.
Los eventos previos a la migración de decisiones pueden mostrar
`decision: null`.

## Preparar la aplicación móvil

La aplicación móvil usa React Native con Expo SDK 58. Se puede ejecutar
localmente desde `mobile/` o mediante el contenedor de desarrollo.

### Opción A: ejecución local

Requisitos:

- Node.js 22 o superior.
- Expo Go en un dispositivo físico, o un emulador Android/iOS.
- El dispositivo y el equipo deben estar en la misma red cuando se use LAN.

```bash
cd mobile
npm install
npm start
```

En la ejecución local, configura `EXPO_PUBLIC_API_URL` en `mobile/.env`. En un
dispositivo físico usa la IP de la computadora en la red local (no
`localhost`); en el emulador Android usa `10.0.2.2` para acceder al host. Por
ejemplo, para un teléfono:

```dotenv
EXPO_PUBLIC_API_URL=http://192.168.1.100:8000
```

Expo detecta automáticamente el host al iniciar con `--lan`. Si necesitas
definirlo manualmente, pon esta variable en `mobile/.env.local` (no en
`mobile/.env`):

```dotenv
REACT_NATIVE_PACKAGER_HOSTNAME=192.168.1.100
```

### Opción B: contenedor Expo

El servicio móvil usa el perfil `mobile`, por lo que no se inicia por defecto
con los servicios de backend:

```bash
docker compose --profile mobile up --build
```

Antes de iniciarlo, configura en `.env` la IP de la máquina que ejecuta
Docker, para que el teléfono pueda descargar el bundle y comunicarse con la
API:

```dotenv
MOBILE_API_URL=http://192.168.1.100:8000
REACT_NATIVE_PACKAGER_HOSTNAME=192.168.1.100
```

Luego abre Expo Go y escanea el QR que muestra el proceso de Expo. Los puertos
de Metro y Expo están publicados en `8081`, `19000`, `19001` y `19002`.

El contenedor prepara el entorno de desarrollo y sirve el bundle; el
emulador o dispositivo sigue siendo necesario para visualizar la aplicación.

Las migraciones se ejecutan desde `api/` con Alembic. `alembic-utils` está
registrado en el entorno de migraciones para detectar y versionar funciones,
vistas y otros objetos reemplazables de PostgreSQL durante la generación
automática:

```bash
cd api
alembic revision --autogenerate -m "describe migration"
alembic upgrade head
```

La migración inicial `20261121_0001_initial_er_schema` crea las cinco tablas
propuestas en el diagrama ER: `usuarios`, `sesiones_anonimas`,
`categorias_material`, `historial_reciclaje` y `detalle_transaccion`.
La revisión `20261128_0002_rewards_and_machine_events` agrega premios,
historial de canjes, eventos de clasificación idempotentes y la restricción del
saldo de puntos. La revisión `20261203_0003_classification_decision` agrega la
decisión de aceptación persistida a los eventos.
La revisión `20261204_0007_seed_material_categories` agrega las categorías
estándar que falten con los puntos iniciales definidos para este proyecto:
botella plástica 10, cartón 0, lata 15 y vidrio 0.

Los puntos iniciales se pueden editar desde el panel administrativo. Los
límites de peso quedan sin configurar y deben definirse después de las pruebas
físicas. Los rangos del módulo de aceptación son valores provisionales
separados; deben reconciliarse con las categorías antes de conectar una
aceptación con una transacción de puntos.
