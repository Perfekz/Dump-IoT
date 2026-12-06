# Contexto de trabajo: Persona A (backend y datos)

## Propósito

Esta guía define el alcance de Persona A para que pueda avanzar en el backend
mientras Persona B prepara la entrada Fog y el módulo de visión. El backend
debe ser útil sin el modelo: puede gestionar categorías y sesiones, pero nunca
debe inventar una clasificación ni otorgar puntos antes de tener una decisión
válida.

## Contexto del proyecto

Dump-IoT es una máquina de reciclaje inteligente. El ESP32 captura una imagen
y lecturas físicas, y las envía a una API FastAPI que se ejecuta en el nodo Fog.
La API coordinará la inferencia visual con el peso y el sensor inductivo,
decidirá si el objeto se acepta y registrará el resultado en PostgreSQL.

El dataset y los scripts de entrenamiento pueden residir en el repositorio
principal bajo `vision/`. La API consumirá un modelo ya entrenado; entrenar no
forma parte de una petición ni del trabajo de Persona A.

## Estado actual

- `api/app/main.py` contiene la aplicación FastAPI, la redirección de `/` a
  Swagger y el endpoint `/health`.
- `api/app/models/` contiene modelos SQLAlchemy para usuarios, sesiones
  anónimas, categorías, historial y detalles.
- `api/app/db/session.py` crea el engine, `SessionLocal` y la dependencia
  `get_db` para las rutas.
- `api/alembic/versions/20261121_0001_initial_er_schema.py` crea las cinco
  tablas del diagrama ER.
- `api/alembic/versions/20261128_0002_rewards_and_machine_events.py` agrega
  premios, canjes, eventos de clasificación y la restricción del saldo.
- `api/alembic/versions/20261203_0003_classification_decision.py` agrega la
  decisión de aceptación persistida al evento de clasificación.
- Alembic carga `Base.metadata` y `alembic-utils` está instalado y registrado
  para futuras entidades PostgreSQL.
- Existen rutas para autenticación, usuarios, categorías, sesiones anónimas,
  reciclaje, historiales, premios, canjes y eventos de máquina.
- El primer administrador se crea manualmente con
  `python -m app.bootstrap_admin`; el registro público siempre crea clientes.
- La categoría ya almacena los puntos por objeto y la respuesta de una
  transacción incluye el desglose por categoría, puntos por objeto y puntos
  totales. Para un usuario registrado, el acumulado se actualiza en la misma
  transacción que el historial y sus detalles.
- Los canjes descuentan puntos disponibles de forma atómica y guardan el costo
  y nombre del premio en el historial.
- El proveedor YOLO11n-cls usa `vision/models/best.pt`; devuelve una clase
  Top-1 y confianza. La imagen no se guarda en PostgreSQL.
- La clasificación combina predicción, peso e inductivo y persiste la decisión
  junto con la inferencia, de forma idempotente por UUID y hash de petición.
- La política de aceptación está conectada al endpoint, pero sus rangos de
  peso y confianza son provisionales. La decisión todavía no crea una
  transacción ni otorga puntos.

La migración `20261121_0001_initial_er_schema` ya fue aplicada. No editarla ni
reutilizar su identificador: todo cambio de esquema debe ir en una revisión
nueva de Alembic.

## Alcance de Persona A

### 1. Conectar FastAPI con PostgreSQL

- La dependencia `get_db` entrega una sesión SQLAlchemy por petición y siempre
  la cierra.
- Definir claramente el manejo de commit y rollback. Una operación de dominio
  que cree historial y detalles debe confirmarse como una única transacción.
- No crear tablas con `Base.metadata.create_all()` al iniciar la API; el
  esquema se administra con Alembic.

### 2. Implementar los primeros endpoints de dominio

Los endpoints de usuario y catálogo no dependen de visión:

- `POST /api/v1/auth/register` y `POST /api/v1/auth/token`: registro cliente e
  inicio de sesión JWT.
- `GET/PATCH /api/v1/users/me` y `GET /api/v1/admin/users`: perfiles con
  autorización por rol.
- `GET/POST /api/v1/categories` y `PATCH /api/v1/categories/{id}`: lectura
  pública y gestión administrativa de categorías/puntos.
- `GET /api/v1/me/recycling-history` y
  `GET /api/v1/admin/recycling-history`: historial propio o global filtrable.
- `GET/POST/PATCH /api/v1/admin/prizes`, `GET /api/v1/prizes` y
  `POST /api/v1/me/redemptions/{id}`: catálogo y canje inmediato.
- `GET /api/v1/me/reward-history` y
  `GET /api/v1/admin/reward-history`: historial de canjes propio o global.
- `GET /api/v1/admin/machine-history`: historial de inferencias y decisiones,
  solo admin.

Las rutas deben validar entrada/salida con schemas Pydantic y delegar la
lógica de persistencia/reglas a servicios. Evitar colocar SQLAlchemy y reglas
de puntos directamente en los endpoints.

El secreto JWT se configura en `JWT_SECRET_KEY` y debe tener al menos 32
caracteres. El token dura `JWT_ACCESS_TOKEN_MINUTES` (30 por defecto). Nunca se
acepta el rol desde el registro público.

### 3. Reglas de puntos y relaciones

- `puntos_otorgados` en `categorias_material` debe representar el valor
  configurado por objeto, sujeto a confirmación del equipo.
- Para una aceptación, `puntos_generados` se calcula en el backend usando la
  categoría; cada detalle expone los puntos por objeto y su subtotal.
  `puntos_totales` suma los subtotales de todos los detalles y, para usuarios
  registrados, se añade atómicamente a `puntos_acumulados`.
- Una fila de `historial_reciclaje` debe corresponder a un usuario registrado
  o a una sesión anónima, nunca a ambos ni a ninguno.
- Validar rango de peso usando los límites almacenados en la categoría.
- El prototipo usa rangos de peso y confianza provisionales para poder probar
  el flujo. Deben calibrarse con muestras físicas y evaluación del modelo; no
  tratarlos como valores definitivos ni confundirlos con los límites de peso
  configurados en `categorias_material`.
- Una predicción de visión por sí sola no concede puntos. La aceptación
  requiere superar las reglas configuradas y las comprobaciones físicas.
- El endpoint de transacciones requiere autenticación de máquina (salvo el modo
  abierto explícito de desarrollo). La integración que garantice que solo una
  decisión Fog validada invoque el servicio sigue pendiente; no conectar el
  endpoint al móvil antes de completar esa integración.
- El canje es inmediato, no maneja inventario y aumenta `puntos_canjeados` solo
  si el saldo disponible alcanza el costo del premio.

## Coordinación con Persona B

El contrato de clasificación está en [fog-api-contract.md](../contratos/fog-api-contract.md):
la petición usa `multipart/form-data` con `metadata` JSON y un archivo `image`;
la metadata incluye UUID `event_id`, `machine_id`, peso, sensor, hora y sesión
anónima opcional. YOLO11n-cls devuelve Top-1, confianza y versión del modelo;
el backend devuelve además una decisión provisional. La respuesta no crea
transacciones ni otorga puntos. El contrato dirigido al ESP32 está en
[firmware-api-contract.md](../contratos/firmware-api-contract.md).

Cuando la inferencia sí se completa, `eventos_clasificacion` persiste las
lecturas, predicción, decisión, versión de modelo y hash de la petición.
Repetir el mismo UUID con los mismos datos devuelve el resultado persistido;
reutilizarlo con datos distintos devuelve `409 EVENT_ID_CONFLICT`. La imagen no
se guarda en PostgreSQL.

La integración del proveedor y la decisión provisional ya están en el
backend. La migración más reciente para persistir la decisión es
`20261203_0003_classification_decision`; no modificar revisiones ya aplicadas.

## Estructura sugerida para los módulos de Persona A

```text
api/app/
├── db/
│   ├── base.py
│   └── session.py
├── models/
├── schemas/
├── routers/
│   ├── categories.py
│   ├── sessions.py
│   └── recycling.py
├── services/
│   ├── category_service.py
│   ├── session_service.py
│   └── recycling_service.py
└── main.py
```

Esta es una guía de organización, no exige crear módulos vacíos. Mantener
funciones simples y evitar capas adicionales si no aportan separación útil.

## Fuera del alcance de Persona A

- Entrenar YOLO o etiquetar el dataset.
- Implementar el clasificador real o escoger sus umbrales sin datos de
  evaluación.
- Permitir que el dispositivo o la aplicación móvil indiquen directamente
  `accepted`, `points` o una predicción confiable.
- Guardar imágenes binarias dentro de PostgreSQL.
- Modificar la migración inicial ya aplicada.
- Guardar secretos, contraseñas locales o claves de máquina en Git. Usar `.env`
  local y mantenerlo ignorado; solo documentar nombres de variables en
  `.env.example`.

## Criterios de terminado

- La API obtiene y cierra sesiones de base de datos correctamente.
- Categorías y sesiones anónimas se pueden consultar/crear mediante la API.
- Los clientes no pueden asignarse roles administrativos ni consultar datos
  privados de otros usuarios.
- Los canjes descuentan saldo y guardan historial como una operación atómica.
- Los eventos y decisiones se registran después de una inferencia exitosa.
  Falta vincular una decisión aceptada a una transacción idempotente y a la
  identidad/sesión activa de la persona.
- Las reglas y persistencia están en servicios testeables.
- Las operaciones que escriben historial y detalles son atómicas.
- No se otorgan puntos desde datos no confiables del cliente.
- Cualquier cambio de esquema tiene una nueva migración reversible.
- Las pruebas cubren entradas válidas, inválidas, restricciones de integridad
  y errores de persistencia.
- La migración se puede aplicar y `alembic check` no detecta diferencias no
  migradas.
- Se documentan endpoints y ejemplos en Swagger o README.

## Validación local

Con Docker Desktop iniciado, desde la raíz del repositorio:

```powershell
docker compose up -d --build db api
docker compose exec -T api python -m alembic upgrade head
docker compose exec -T api python -m alembic current
docker compose exec -T api python -m alembic check
```

El hostname `db` del `DATABASE_URL` resuelve dentro de la red de Compose, no
desde Python ejecutado directamente en Windows. Ejecutar Alembic dentro del
contenedor API, o configurar una URL de host que use `localhost` y el puerto
publicado para una ejecución local fuera de Docker.

Para las pruebas:

```powershell
Set-Location api
python -m pytest tests
```

Si el contenedor API todavía no incluye la migración nueva, reconstruirlo antes
de `exec`; si no hay un contenedor API en ejecución, se puede usar un contenedor
temporal con `docker compose run --rm --build api python -m alembic upgrade head`.
