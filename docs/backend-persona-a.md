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
- `api/app/db/session.py` crea el engine y `SessionLocal`, pero todavía falta
  conectarlo a las rutas mediante una dependencia de sesión.
- `api/alembic/versions/20261121_0001_initial_er_schema.py` crea las cinco
  tablas del diagrama ER.
- Alembic carga `Base.metadata` y `alembic-utils` está instalado y registrado
  para futuras entidades PostgreSQL.
- Todavía no existen routers funcionales de categorías, sesiones o reciclaje.

La migración `20261121_0001_initial_er_schema` ya fue aplicada. No editarla ni
reutilizar su identificador: todo cambio de esquema debe ir en una revisión
nueva de Alembic.

## Alcance de Persona A

### 1. Conectar FastAPI con PostgreSQL

- Crear una dependencia `get_db` que entregue una sesión SQLAlchemy por
  petición y siempre la cierre.
- Definir claramente el manejo de commit y rollback. Una operación de dominio
  que cree historial y detalles debe confirmarse como una única transacción.
- No crear tablas con `Base.metadata.create_all()` al iniciar la API; el
  esquema se administra con Alembic.

### 2. Implementar los primeros endpoints de dominio

Empezar por operaciones que no dependen de visión:

- `GET /api/v1/categories`: consultar categorías, pesos permitidos y puntos.
- `POST /api/v1/anonymous-sessions`: crear una sesión anónima.
- Preparar servicios para registrar una transacción de reciclaje y sus
  detalles, pero aceptar puntos únicamente desde una decisión validada del
  backend, nunca desde un valor enviado por el móvil o el ESP32.
- Preparar consultas de historial con autorización adecuada. No exponer
  historiales anónimos usando únicamente un ID secuencial como credencial.

Las rutas deben validar entrada/salida con schemas Pydantic y delegar la
lógica de persistencia/reglas a servicios. Evitar colocar SQLAlchemy y reglas
de puntos directamente en los endpoints.

### 3. Reglas de puntos y relaciones

- `puntos_otorgados` en `categorias_material` debe representar el valor
  configurado por objeto, sujeto a confirmación del equipo.
- Para una aceptación, `puntos_generados` se calcula en el backend usando la
  categoría; `puntos_totales` es el total de los detalles de la transacción.
- Una fila de `historial_reciclaje` debe corresponder a un usuario registrado
  o a una sesión anónima, nunca a ambos ni a ninguno.
- Validar rango de peso usando los límites almacenados en la categoría.
- No fijar todavía rangos ni umbrales de confianza arbitrarios: se acuerdan
  con pruebas físicas y evaluación del modelo.
- Una predicción de visión por sí sola no concede puntos. La aceptación
  requiere superar las reglas configuradas y las comprobaciones físicas.

## Coordinación con Persona B

El contrato inicial acordado está en [fog-api-contract.md](fog-api-contract.md):
la petición usa `multipart/form-data` con `metadata` JSON y un archivo `image`;
la metadata incluye UUID `event_id`, `machine_id`, peso, sensor, hora y sesión
anónima opcional. El proveedor de visión devuelve detecciones, confianza y
versión del modelo, pero no aceptación ni puntos. Mientras el proveedor real
no esté configurado, la ruta devuelve `503 VISION_UNAVAILABLE` y no persiste.

El endpoint de Persona B valida y procesa la imagen, pero el esquema actual no
guarda eventos, máquinas ni referencias de imágenes. Persona A debe acordar el
modelo y añadir una migración nueva para la persistencia idempotente del
evento; después de eso se conectará el volumen local de capturas a ese
repository. Las imágenes no se guardan en PostgreSQL.

Persona A debe ser responsable de las revisiones Alembic y del modelo/repository
de eventos que se acuerde. Persona B puede implementar el router de recepción
y el adaptador `VisionProvider` en sus propios módulos, trabajando contra ese
contrato. Así se evita que ambas personas editen la misma migración.

Una posible ampliación, que debe aprobarse antes de codificar, es una tabla
`eventos_clasificacion` con UUID único de evento, máquina, lecturas físicas,
estado, metadatos de predicción, decisión y referencia a la transacción
resultante. La imagen se guarda fuera de PostgreSQL; la base de datos almacena
su ruta o identificador.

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
docker compose exec -T api alembic upgrade head
docker compose exec -T api alembic current
docker compose exec -T api alembic check
```

Para las pruebas:

```powershell
Set-Location api
python -m pytest tests
```

No usar `docker compose run api ...` para migrar si ya existe un contenedor API
con el nombre del proyecto; ejecutar Alembic con `docker compose exec -T api`
evita crear otra instancia con el mismo nombre.
