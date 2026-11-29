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
- [Guía de trabajo para Persona A (backend y datos)](docs/backend-persona-a.md).
- [Contrato inicial de entrada Fog](docs/fog-api-contract.md).

## Ejecución con Docker Compose

1. Copia `.env.example` a `.env` y ajusta los valores.
2. Ejecuta `docker compose up --build`.
3. API: <http://localhost:8000/health>
4. Panel: <http://localhost:5173>

## Preparar la aplicación móvil

La aplicación móvil usa React Native con Expo. Se puede ejecutar localmente
desde `mobile/` o mediante el contenedor de desarrollo.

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

Para acceder a la API desde un dispositivo físico, configura en `.env` una
dirección accesible desde ese dispositivo, no `localhost`. Por ejemplo:

```dotenv
MOBILE_API_URL=http://192.168.1.100:8000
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

Los límites de peso y los puntos de cada categoría deben configurarse después
de las pruebas físicas; la migración deja esos valores pendientes sin inventar
umbrales todavía.
