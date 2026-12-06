# Contexto técnico y ejecución de Dump-IoT

**Actualizado:** 6 de diciembre de 2026  
**Propósito:** referencia única para entender el estado del prototipo, levantar
los servicios locales y probar sus flujos principales.

## 1. Propósito y alcance

Dump-IoT es un prototipo de máquina de reciclaje que recibe imágenes y
mediciones, clasifica el material con un modelo de visión y evalúa si el objeto
puede aceptarse. Incluye una API FastAPI, una base PostgreSQL, un panel web de
administración y una app móvil para usuarios.

El firmware MicroPython para ESP32-S3 está en `firmware/esp32/`; todavía no se
ha validado en la máquina completa. La integración está descrita en
[firmware-api-contract.md](../contratos/firmware-api-contract.md). El sistema no debe
tratarse como una máquina de producción: los rangos de aceptación y la
precisión del modelo requieren validación con hardware y muestras reales.

## 2. Estructura del repositorio

- `api/`: FastAPI, modelos SQLAlchemy, reglas de aceptación, servicios,
  endpoints, pruebas y migraciones Alembic.
- `web-admin/`: panel administrativo React servido por Vite.
- `mobile/`: app React Native con Expo Go para usuarios, QR fijo y confirmación
  temporal del material.
- `vision/`: clasificador YOLO y pesos del modelo (`vision/models/best.pt`)
  utilizados por la API.
- `hardware/`: esquemático de conexiones y modelos 3D de la cabina.
- `api/app/vision/cabin/`: detector OpenCV de cabina vacía y sus fotos de
  referencia ([cabin-detection.md](../vision/cabin-detection.md)).
- `firmware/esp32/`: firmware MicroPython (balanza, sensor inductivo, cámara,
  servos y cliente de la API).
- `docs/`: documentación agrupada por tema: `guias/`, `arquitectura/`
  (incluye el diagrama ER), `contratos/`, `vision/`, `historico/` y `assets/`.
- `docker-compose.yml`: servicios locales PostgreSQL, API y panel web. Expo es
  opcional y se inicia con el perfil `mobile` o desde la carpeta móvil.

## 3. Componentes y flujos actuales

### Clasificación inmediata

`POST /api/v1/classifications` recibe una imagen y sus metadatos, devuelve una
predicción y una decisión preliminar, y persiste el evento. Este flujo no
crea una transacción ni otorga puntos.

### QR, revisión humana y puntos

1. El QR fijo identifica la máquina con el enlace
   `dumpiot://machine/{machine_id}`.
2. Un usuario autenticado reserva esa máquina; la sesión dura **30 minutos**.
3. La sesión empieza con el estado de cámara `UNKNOWN`. El ESP32 consulta
   `/api/v1/machines/{machine_id}/session-state`. Cuando la balanza lee vacío,
   envía una foto a `/api/v1/machines/{machine_id}/chamber-image`; la API la
   compara con las referencias de cabina vacía y registra `EMPTY` solo si
   cámara y balanza coinciden. Con un objeto en la balanza reporta `OCCUPIED`
   en `/chamber-state`. Todo con `X-Machine-Key`. `EMPTY` solo significa lista
   cuando el reporte tiene menos de 15 segundos; el intervalo de reporte es
   5 segundos.
4. La máquina envía una captura a `POST /api/v1/classifications/pending` con
   su `machine_session_id`, metadatos e imagen. La llamada requiere
   `X-Machine-Key` cuando la clave está configurada.
5. El titular ve la imagen en la app y confirma una categoría dentro de
   **10 minutos**. La predicción original se conserva y la API calcula la
   decisión efectiva usando la confirmación y las mediciones físicas.
6. Cuando el ESP32 vuelve a reportar `EMPTY` y no hay revisión pendiente, la
   app muestra una pantalla completa con opciones para continuar o finalizar.
   La API rechaza el cierre desde la app si la cámara no está vacía según un
   reporte reciente o queda una revisión pendiente.
7. Al finalizar la sesión, la API registra una transacción para las
   clasificaciones cuya decisión efectiva sea `ACCEPTED`. Los puntos por objeto
   salen de `categorias_material.puntos_otorgados`. Los rechazos, resultados
   inconclusos y objetos sin confirmar no generan puntos.
8. La transacción se enlaza a los eventos para que repetir el cierre no duplique
   puntos. La app actualiza el perfil y muestra el saldo nuevo.

Las imágenes pendientes se guardan **solo en memoria** del proceso API. Se
eliminan al expirar o completar la revisión, y se pierden si se reinicia el
API. Este flujo de prueba requiere una sola instancia de API.

### Roles y autenticación

- El registro público crea cuentas de usuario normal.
- El administrador inicial se crea de forma interactiva con
  `app.bootstrap_admin`.
- Los endpoints de usuario usan `Authorization: Bearer <JWT>`.
- Los endpoints llamados por máquina usan `X-Machine-Key` si
  `MACHINE_API_KEY` está configurada.
- El modo `ALLOW_UNAUTHENTICATED_MACHINES=true` es solo para una red local
  controlada; no debe usarse en redes no confiables.

## 4. Requisitos y configuración local

Requisitos:

- Docker Desktop en ejecución.
- Node.js 22 o superior y npm para ejecutar Expo localmente.
- Expo Go en un teléfono físico si se probará la app móvil.

Desde PowerShell, en la raíz del repositorio, crea la configuración local:

```powershell
Copy-Item .env.example .env
notepad .env
```

Configura en `.env`:

- `JWT_SECRET_KEY`: secreto aleatorio de al menos 32 caracteres.
- `POSTGRES_PASSWORD`: contraseña local no trivial para PostgreSQL.
- `MACHINE_API_KEY`: reemplaza el valor de ejemplo por una clave privada para
  las solicitudes de máquina.
- `VITE_API_URL=http://api:8000` cuando el panel corre en Docker Compose. Este
  valor es el destino del proxy de Vite dentro de la red de Docker.

No copies secretos al repositorio, a un QR, a capturas públicas ni a este
documento. `.env` está ignorado por Git. Compose publica la API en las
interfaces del host por defecto; limita el acceso con el firewall de Windows y
no expongas el puerto a redes no confiables.

## 5. Levantar el proyecto completo con Docker

Ejecuta estos comandos desde la raíz:

```powershell
docker compose up -d --build db api web-admin
docker compose ps
docker compose exec api python -m alembic upgrade head
```

La migración actual en el repositorio es `20261204_0007`. Esta revisión agrega
las categorías estándar que falten: botella plástica (10 puntos), cartón (0),
lata (15) y vidrio (0). Los puntos se pueden editar desde el panel
administrativo; los rangos de peso quedan sin configurar hasta realizar
pruebas físicas. Verifica la revisión aplicada y el estado de la API:

```powershell
docker compose exec api python -m alembic current
Invoke-RestMethod http://localhost:8000/health
```

Crea el administrador inicial una sola vez. El comando solicita nombre, correo
y contraseña en la terminal:

```powershell
docker compose exec api python -m app.bootstrap_admin
```

Servicios iniciados:

| Servicio | URL local |
|---|---|
| Panel administrativo | [http://localhost:5173](http://localhost:5173) |
| Salud de API | [http://localhost:8000/health](http://localhost:8000/health) |
| Swagger / OpenAPI interactivo | [http://localhost:8000/docs](http://localhost:8000/docs) |
| ReDoc | [http://localhost:8000/redoc](http://localhost:8000/redoc) |
| Esquema OpenAPI JSON | [http://localhost:8000/openapi.json](http://localhost:8000/openapi.json) |

Comandos útiles:

```powershell
docker compose logs -f --tail=100 api web-admin db
docker compose up -d --build api web-admin
docker compose down
```

`docker compose down` conserva el volumen de PostgreSQL. No agregues `-v`
salvo que quieras borrar permanentemente la base local.

## 6. Ejecutar y probar la app móvil

Para un teléfono físico, el PC y el teléfono deben estar conectados a la misma
Wi-Fi o al mismo hotspot.

1. Encuentra la IPv4 de Wi-Fi del PC:

   ```powershell
   ipconfig
   ```

2. En `mobile/.env`, configura la URL de la API con la IP actual del PC. Para
   fijar manualmente el host de Metro, usa `mobile/.env.local`; Expo detecta el
   host automáticamente con `--lan`:

   ```dotenv
   EXPO_PUBLIC_API_URL=http://<IP-DEL-PC>:8000
   ```

   Solo si necesitas fijar el host de Metro:

   ```dotenv
   REACT_NATIVE_PACKAGER_HOSTNAME=<IP-DEL-PC>
   ```

   En el teléfono no uses `localhost`: apuntaría al propio teléfono. Permite
   Node.js/Expo en el firewall de Windows si la red lo solicita.

3. Inicia Expo en otra ventana de PowerShell:

   ```powershell
   Set-Location mobile
   npm install
   npx expo start --lan
   ```

4. Abre Expo Go y escanea el QR que aparece en la terminal. Mantén Metro
   ejecutándose durante la prueba.

Para el emulador Android local, configura
`EXPO_PUBLIC_API_URL=http://10.0.2.2:8000`.

Expo también puede ejecutarse como servicio Compose opcional. Para un teléfono,
define `MOBILE_API_URL` y `REACT_NATIVE_PACKAGER_HOSTNAME` con la IPv4 actual
del PC en `.env`, y luego ejecuta:

```powershell
docker compose --profile mobile up --build
```

La app móvil se sirve en Metro (puerto `8081`); la API sigue usando el puerto
`8000`.

## 7. Enlaces y pasos para pruebas funcionales

Empieza por [Swagger](http://localhost:8000/docs). Las rutas tienen el prefijo
`/api/v1`.

| Prueba | Ruta | Requisitos |
|---|---|---|
| Registrar un usuario | `POST /api/v1/auth/register` | Nombre, correo y contraseña. |
| Obtener JWT | `POST /api/v1/auth/token` | Formulario `username` y `password`. |
| Consultar perfil y puntos | `GET /api/v1/users/me` | JWT de usuario. |
| Iniciar sesión QR | `POST /api/v1/machine-sessions` | JWT; `machine_id`. |
| Consultar sesión y cámara desde ESP32 | `GET /api/v1/machines/{machine_id}/session-state` | `X-Machine-Key`; devuelve `IDLE` o la sesión activa. |
| Confirmar cabina vacía con foto | `POST /api/v1/machines/{machine_id}/chamber-image` | `X-Machine-Key`; multipart `sensor_ocupado` (`true`/`false`) e `image`. Prueba con `api/app/vision/cabin/references/cabin_empty_1.jpeg`. |
| Reportar cámara ocupada | `POST /api/v1/machines/{machine_id}/chamber-state` | `X-Machine-Key`; JSON `{"estado_camara":"OCCUPIED"}`. `EMPTY` por JSON solo con `CHAMBER_EMPTY_REQUIRES_CAMERA=false`. |
| Clasificar inmediatamente | `POST /api/v1/classifications` | Multipart `metadata` e `image`; clave de máquina si está configurada. |
| Enviar captura para revisión | `POST /api/v1/classifications/pending` | Sesión QR activa, multipart `machine_session_id`, `metadata`, `image` y clave de máquina si está configurada. |
| Ver objeto pendiente | `GET /api/v1/machine-sessions/current/pending-object` | JWT del titular de la sesión. |
| Confirmar categoría | `POST /api/v1/machine-sessions/current/pending-object/{pending_id}/review` | JWT; `material_confirmado` entre `BOTELLA_PLASTICA`, `CARTON`, `LATA`, `VIDRIO`. |
| Finalizar sesión y acreditar | `POST /api/v1/machine-sessions/{session_id}/finish` | JWT del titular; cuerpo JSON requerido, por ejemplo `{}` o `{"motivo":"..."}`; requiere `EMPTY` confirmado por cámara hace menos de 15 s, acredita solo eventos `ACCEPTED`. |
| Ver imagen pendiente | `GET /api/v1/machine-sessions/current/pending-object/{pending_id}/image` | JWT del titular de la sesión. |
| Consultar historial de reciclaje | `GET /api/v1/me/recycling-history` | JWT de usuario. |
| Consultar resultado desde la máquina | `GET /api/v1/classifications/pending/{pending_id}?machine_id=RVM-01` | Clave de máquina si está configurada. |
| Configurar puntos por categoría | `PATCH /api/v1/categories/{id}` | JWT de administrador; establecer `puntos_otorgados`. |

Para probar la revisión desde el teléfono:

1. Registra o inicia sesión en la app como usuario normal.
2. Escanea un QR de prueba con el contenido `dumpiot://machine/RVM-01`.
3. Desde el simulador de máquina o Swagger, envía una captura con el mismo
   `machine_id`, el `machine_session_id` activo y `anonymous_session_id: null`.
4. Confirma la categoría en la app antes de que venza el objeto pendiente.
5. Envía `cabin_empty_1.jpeg` a `chamber-image` con `sensor_ocupado=false`
   (antes de 15 s de finalizar) para que la cabina quede vacía.
6. Finaliza la sesión desde la app. Consulta el saldo en Inicio o en el perfil,
   y los detalles en el historial.

Una clasificación aceptada solo recibe puntos si hay una categoría configurada
para ese material. El administrador configura el valor por objeto en
`categorias_material.puntos_otorgados`. El endpoint clásico
`POST /api/v1/classifications` no crea la transacción de puntos.

Sin la máquina física, la carga de imagen para esta prueba se simula desde
Swagger, una herramienta HTTP o un script local.

## 8. Pruebas y compilaciones

Pruebas focalizadas de sesiones, revisión y recompensas, desde la raíz:

```powershell
docker compose exec -T api python -m pytest -q `
  tests/test_machine_sessions.py `
  tests/test_classifications.py `
  tests/test_new_endpoints.py `
  tests/test_persona_a.py `
  tests/test_cabin_detection.py
```

Evaluar las referencias de cabina vacía (cada una contra las demás):

```powershell
docker compose exec api python -m app.vision.cabin.cli --evaluate-references
```

Si tu versión de PowerShell no acepta el acento grave de continuación, ejecuta
el comando en una sola línea.

Compilar el panel:

```powershell
Set-Location web-admin
npm install
npm run build
```

Exportar el bundle Android de Expo:

```powershell
Set-Location mobile
npm install
npx expo export --platform android
```

Para detener Expo o Vite, usa `Ctrl+C` en la terminal correspondiente.

## 9. Limitaciones y documentación relacionada

- Los rangos de peso de aceptación son provisionales y deben validarse con la
  máquina real.
- Una imagen de prueba fue clasificada incorrectamente como
  `BOTELLA_PLASTICA` con confianza cercana a 99%; la confianza del modelo no
  garantiza precisión. La confirmación humana es parte del prototipo.
- Las imágenes pendientes no son persistentes; evita reiniciar la API mientras
  haya una confirmación en curso.
- Para varias réplicas de API, la cola temporal debe migrar a un almacén
  compartido antes de desplegar.
- No se ha verificado el comportamiento con firmware ESP32 ni con sensores
  físicos.
- El detector de cabina vacía no está calibrado: con las referencias actuales,
  las fotos vacías nuevas superan el umbral y se marcan ocupadas. Mientras no se
  calibre, la app no ofrecerá finalizar salvo en modo solo balanza
  (`CHAMBER_EMPTY_REQUIRES_CAMERA=false` y `USAR_CAMARA_PARA_VACIO = False`).
  Ver [cabin-detection.md](../vision/cabin-detection.md).

Documentación complementaria:

- [Guía paso a paso local](../guias/ejecucion-local.md)
- [Contrato del flujo de firmware](../contratos/firmware-api-contract.md)
- [Contrato de clasificación Fog](../contratos/fog-api-contract.md)
- [Detección de cabina vacía con cámara](../vision/cabin-detection.md)
- [Guía de backend y datos (histórico)](../historico/backend-persona-a.md)
