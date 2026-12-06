# Contrato de integración firmware ↔ Fog API

**Estado:** contrato de prototipo para la demostración  
**Actualizado:** 4 de diciembre de 2026
**Destinatarios:** equipo de firmware/ESP32 y equipo de backend

Este documento describe cómo el firmware debe enviar una captura y las
lecturas de la máquina al nodo Fog, y cómo interpretar la respuesta. Los
umbrales y rangos indicados son provisionales; no representan una calibración
final de la máquina.

## Qué está disponible hoy

- `POST /api/v1/classifications` recibe una imagen y sus metadatos, ejecuta
  YOLO11n-cls y devuelve la predicción junto con una decisión de aceptación.
- `POST /api/v1/classifications/pending` permite un flujo alternativo para
  pruebas: liga la captura a una sesión QR activa, la muestra temporalmente en
  la app y no devuelve una decisión final hasta que el usuario confirme el
  material.
- El evento, la predicción y la decisión se guardan de forma idempotente por
  `event_id`. El historial administrativo también puede mostrar la decisión.
- La app y el backend permiten reservar por QR una sesión de treinta minutos.
- El ESP32 puede consultar si la máquina tiene una sesión activa y reportar si
  la cámara está vacía u ocupada. La app muestra la opción de continuar o
  finalizar solo cuando recibe un reporte reciente de cámara vacía.
- `EMPTY` significa que la balanza **y** la cámara confirman que no queda
  ningún objeto y que el mecanismo está en estado seguro para recibir otro. La
  API compara la foto con las referencias de cabina vacía (módulo de Erick,
  ver [cabin-detection.md](../vision/cabin-detection.md)) y registra el estado.
- Por defecto (`CHAMBER_EMPTY_REQUIRES_CAMERA=true`), `EMPTY` solo se acepta
  desde `POST /machines/{machine_id}/chamber-image`; el reporte JSON de
  `EMPTY` responde `409 CAMERA_CONFIRMATION_REQUIRED`.
- Los umbrales de la cámara aún no están calibrados con fotos reales: con las
  referencias actuales casi cualquier foto nueva se marca ocupada. Ver la
  sección 6 de [cabin-detection.md](../vision/cabin-detection.md) antes de la prueba
  física.
- La imagen del flujo pendiente se mantiene en memoria del API por un máximo
  de diez minutos para permitir la confirmación; no es almacenamiento durable
  y se pierde si el API reinicia.
- El backend conserva el hash de la imagen para detectar reintentos, pero no
  guarda los bytes de la captura; el firmware debe mantenerlos mientras pueda
  necesitar reintentar el mismo evento.

## Configuración local del ESP32

La configuración local vive en `firmware/esp32/firmware_config.py`, archivo
ignorado por Git. Para prepararla, copia
`firmware/esp32/firmware_config.example.py` con ese nombre y completa la red
Wi-Fi, la URL accesible de Fog, el ID de máquina y la clave. Sube ese archivo a
la placa junto con `main.py`. No uses `localhost`: el ESP32 debe poder alcanzar
esa dirección desde su red.

El firmware avisa si la URL usa HTTP sin cifrado; ese modo es solo para una red
local controlada. Si los valores que antes estaban escritos en `main.py` eran
reales, cámbialos: quitarlos del archivo actual no los elimina del historial de
Git.

`captured_at` se emite en UTC (`Z`). El firmware requiere que NTP sincronice el
reloj antes de iniciar; si falla, se detiene en vez de enviar una fecha
inventada.
- El endpoint clásico `POST /api/v1/classifications` no crea transacciones ni
  acredita puntos. En el flujo QR, al finalizar la sesión se registra una
  transacción por los objetos aceptados y se aplican los puntos configurados
  para cada categoría.
- La sesión anónima existente no representa todavía una sesión de usuario
  iniciada por QR ni reserva una máquina.
- Los códigos de destino de la respuesta son lógicos. No accionan directamente
  motores, compuertas ni otros actuadores.

## Conexión inalámbrica inicial (Wi-Fi en la LAN)

La primera conexión es ESP32 ↔ Fog por Wi-Fi dentro de la misma red local; no
publica la API en Internet. Conectar ambos a una red privada que no tenga
aislamiento entre clientes y usar una IP estable para la computadora Fog.
En Windows, consultar `ipconfig` y usar la dirección IPv4 del adaptador Wi-Fi,
no `127.0.0.1`, `localhost` ni la IP de Docker.

En el `.env` local de la computadora, configurar:

```dotenv
API_BIND_ADDRESS=192.168.1.10
API_PORT=8000
```

Reemplazar `192.168.1.10` por la IP real del adaptador Wi-Fi. Luego recrear la
API con `docker compose up -d --force-recreate api` y comprobar desde la
computadora `http://192.168.1.10:8000/health`. Para que la dirección no cambie,
reservarla en el router. El binding predeterminado sigue siendo `127.0.0.1`.

En Windows, antes de cambiar el binding, comprobar que el adaptador Wi-Fi es
una red Privada controlada. Si aparece como Pública, mantener el binding en
`127.0.0.1`. En una PowerShell ejecutada como Administrador, y solo en una red
confiable, se puede cambiar el perfil y permitir TCP/8000 únicamente desde la
subred local:

```powershell
Set-NetConnectionProfile -InterfaceAlias "Wi-Fi" -NetworkCategory Private
New-NetFirewallRule -DisplayName "Dump-IoT Fog API (LAN)" -Direction Inbound `
  -Action Allow -Protocol TCP -LocalPort 8000 -Profile Private `
  -RemoteAddress LocalSubnet -InterfaceAlias "Wi-Fi"
```

Después configurar `API_BIND_ADDRESS` con la IPv4 Wi-Fi del host y
`API_PORT=8000`, y recrear la API. No crear una regla para redes Públicas ni
configurar reenvío de puertos en el router. El `.env` local no debe copiarse al
repositorio.

Para probar desde MicroPython, subir al ESP32 el mismo `firmware_config.py`
que usa `main.py` (con `WIFI_SSID`, `WIFI_PASSWORD` y `FOG_BASE_URL`) y
ejecutar `firmware/esp32/wifi_smoke_test.py`. El archivo de configuración real
está excluido de Git. La prueba conecta a Wi-Fi y consulta `/health`; confirma
la conectividad, pero todavía no envía una clasificación ni sustituye la
prueba del endpoint con una captura.

La prueba usa HTTP sin cifrar y solo es apropiada para una red de laboratorio
privada y controlada. Mantener configurada `MACHINE_API_KEY` para las
clasificaciones; para redes no confiables o acceso por Internet hace falta
HTTPS y un mecanismo de acceso remoto acordado. No exponer PostgreSQL ni abrir
puertos públicos.

## Secuencia esperada en el ESP32

1. Consultar `GET /api/v1/machines/{machine_id}/session-state` con
   `X-Machine-Key`. Para el flujo QR, si `estado_sesion` es `IDLE`, esperar sin
   iniciar un ciclo. Si es `ACTIVE`, conservar `id_sesion_maquina` para enviar
   capturas. El flujo clásico sin QR sigue siendo independiente.
2. Detectar localmente la presencia de un objeto en la cabina con la balanza.
   Si lee vacío, enviar una foto a `chamber-image` con `sensor_ocupado=false`
   y esperar; no clasificar. Si la API responde `OCCUPIED` (la cámara ve algo
   que la balanza no), no clasificar y repetir la foto cada 2 s.
3. Obtener una lectura de peso en gramos, el estado inductivo y una captura del
   mismo objeto.
4. Crear un UUID nuevo para ese objeto y conservar juntos el UUID, los
   metadatos y los bytes de la imagen hasta obtener una respuesta definitiva.
5. Si hay una sesión QR activa para la máquina, enviar la captura al endpoint
   pendiente e incluir su `machine_session_id`. Si se opera sin sesión QR,
   puede utilizarse el flujo clásico `POST /api/v1/classifications`.
6. Para el flujo pendiente, guardar el `pending_id` de la respuesta y consultar
   periódicamente el resultado usando la misma clave de máquina. Mientras el
   resultado sea `PENDING`, no accionar ningún mecanismo.
7. Cuando el resultado sea `COMPLETED`, interpretar
   `result.decision.status` y `result.decision.destination`. La máquina debe
   mapear los destinos lógicos a sus mecanismos físicos.
8. Si se pierde una respuesta o hay un error de transporte, cualquier reintento
   debe usar el mismo UUID, los mismos valores de metadatos y exactamente los
   mismos bytes de imagen. El tiempo de espera, el número de reintentos y la
   acción física de contingencia todavía deben acordarse con el equipo.
9. Después de completar la decisión y el movimiento físico, esperar a que la
   balanza lea vacío y confirmar con fotos en `chamber-image` hasta que la API
   registre `EMPTY`. Si no ocurre en 120 s, detenerse en estado seguro.

No enviar una captura de nuevo como si fuera el mismo evento después de tomar
otra foto o cambiar las lecturas. Eso es un evento distinto y requiere un UUID
nuevo.

## Petición HTTP

```text
POST {FOG_BASE_URL}/api/v1/classifications
Content-Type: multipart/form-data; boundary={boundary}
X-Machine-Key: {clave de máquina, cuando esté configurada}
```

La petición contiene dos partes:

| Parte | Contenido |
|---|---|
| `metadata` | Campo de texto con un objeto JSON; no se envía como archivo ni como imagen en Base64 |
| `image` | Bytes originales de la captura en JPEG o PNG |

El límite de la API es **8 MiB** por imagen y **20 megapíxeles**. El modelo
redimensiona internamente para inferencia; el firmware no debe asumir que la
captura tiene que ser de 320 × 320. La resolución final de la cámara todavía
no está acordada.

Ejemplo del valor de `metadata`:

```json
{
  "event_id": "d2719b5b-86dd-48cf-9f48-eef46a60f6ea",
  "machine_id": "RVM-01",
  "weight_g": 25.0,
  "metal_detected": false,
  "captured_at": "2026-12-03T13:00:00-05:00",
  "anonymous_session_id": null
}
```

### Campos de `metadata`

| Campo | Requisito y significado |
|---|---|
| `event_id` | UUID único por objeto/ciclo. Reutilizarlo solo al reintentar exactamente la misma petición. |
| `machine_id` | Identificador estable de la máquina, de 1 a 64 caracteres. |
| `weight_g` | Peso no negativo en gramos; hasta 3 decimales. No enviar otra unidad. |
| `metal_detected` | Booleano `true` o `false` leído para ese objeto. `false` no significa “sensor averiado”. |
| `captured_at` | Fecha y hora ISO 8601 con zona horaria, por ejemplo `-05:00` o `Z`. |
| `anonymous_session_id` | Entero positivo o `null`; es opcional. En el flujo QR autenticado debe ser `null`; el endpoint clásico puede usar una sesión anónima válida. |

El endpoint de clasificación no tiene campos para presencia, recipiente lleno
ni estado de salud de sensores; la disponibilidad de la cámara se reporta en
las rutas de estado descritas arriba. No inventar campos de metadatos ni
sustituir una lectura inválida por cero o `false`. Si el firmware no puede
obtener las lecturas, debe detener el ciclo y tratarlo como una condición
operativa local.

En MicroPython se puede serializar el objeto JSON con `ujson.dumps(metadata)`.
El cliente HTTP debe enviar ese resultado como la parte de texto `metadata` y
los bytes JPEG/PNG como la parte binaria `image`. Si la biblioteca HTTP no
soporta multipart, el firmware debe armar correctamente el cuerpo con un
boundary y separadores CRLF; no debe concatenar JSON e imagen como un único
campo ni codificar la imagen en Base64.

La estructura multipart en el cable es equivalente a esta; los `\r\n` son
saltos de línea CRLF y `<bytes JPEG>` representa los bytes binarios, no texto:

```text
--BOUNDARY\r\n
Content-Disposition: form-data; name="metadata"\r\n
Content-Type: application/json\r\n
\r\n
{"event_id":"...","machine_id":"RVM-01", ...}\r\n
--BOUNDARY\r\n
Content-Disposition: form-data; name="image"; filename="capture.jpg"\r\n
Content-Type: image/jpeg\r\n
\r\n
<bytes JPEG>\r\n
--BOUNDARY--\r\n
```

El encabezado HTTP debe usar el mismo valor:
`Content-Type: multipart/form-data; boundary=BOUNDARY`.

## Estado de disponibilidad de la máquina

El ESP32 lee los sensores y toma las fotos; la API decide si la foto muestra la
cabina vacía y combina ese resultado con la balanza. Los estados son:

- `OCCUPIED`: hay un objeto en la cámara o el ciclo todavía no terminó.
- `OCCUPIED` no significa que el recipiente final de reciclaje esté lleno; ese
  estado no forma parte de este contrato.
- `EMPTY`: la cámara está vacía y el mecanismo está seguro para recibir el
  siguiente objeto.
- `UNKNOWN`: estado inicial de la sesión en la API; el firmware no lo envía.

Antes de comenzar un ciclo, consultar:

```text
GET {FOG_BASE_URL}/api/v1/machines/{machine_id}/session-state
X-Machine-Key: {clave de máquina}
```

Con una sesión activa la respuesta es:

```json
{
  "machine_id": "RVM-01",
  "estado_sesion": "ACTIVE",
  "id_sesion_maquina": "2e0c0189-2821-4ee2-9fb5-719875c76513",
  "estado_camara": "UNKNOWN",
  "fecha_estado_camara": null
}
```

Sin sesión activa, la API responde `estado_sesion: "IDLE"` y los tres campos de
sesión/estado de cámara son `null`. El ESP32 debe esperar y no aceptar un nuevo
objeto cuando la sesión está `IDLE`.

El firmware consulta el estado de sesión cada tres segundos mientras espera y
vuelve a consultarlo antes de iniciar un ciclo físico. Las lecturas locales del
sensor entre consultas no deben generar GET adicionales.

Para confirmar que la cabina está vacía (y mantener vigente ese estado), el
firmware envía una foto:

```text
POST {FOG_BASE_URL}/api/v1/machines/{machine_id}/chamber-image
Content-Type: multipart/form-data; boundary={boundary}
X-Machine-Key: {clave de máquina}
```

| Parte | Contenido |
|---|---|
| `sensor_ocupado` | `true`/`false` según la balanza. |
| `image` | Foto JPEG de la cabina (`filename="cabina.jpg"`). |

La API registra `EMPTY` solo si la cámara ve la cabina vacía y
`sensor_ocupado` es `false`; en cualquier otro caso registra `OCCUPIED`. La
respuesta incluye `estado_camara` (registrado) y `deteccion_camara` con el
porcentaje de cambio, el umbral y la referencia más parecida. La foto no se
guarda salvo que la API tenga `CABIN_CAPTURE_DIR` configurado para calibrar.

Para mantener `OCCUPIED` mientras hay un objeto en la balanza no hace falta
foto:

```text
POST {FOG_BASE_URL}/api/v1/machines/{machine_id}/chamber-state
Content-Type: application/json
X-Machine-Key: {clave de máquina}
```

```json
{"estado_camara":"OCCUPIED"}
```

`{"estado_camara":"EMPTY"}` por esta ruta solo se acepta si la API tiene
`CHAMBER_EMPTY_REQUIRES_CAMERA=false` (pruebas sin cámara; en el firmware,
`USAR_CAMARA_PARA_VACIO = False`). Si no hay sesión activa, ambas rutas
responden `409 MACHINE_SESSION_NOT_ACTIVE`.

Como valor inicial para integración, el firmware envía el estado cuando cambie
y lo repite cada **5 segundos** mientras la sesión permanezca activa (con foto
si la balanza lee vacío). Si la cámara responde `OCCUPIED` con la balanza
vacía, vuelve a fotografiar cada **2 segundos**.
La API y la app consideran utilizable `EMPTY` solo durante **15 segundos**
desde el último reporte; después la app vuelve a esperar. Estos intervalos son
parámetros provisionales para acordar y probar con Erick y el equipo de
firmware. La marca de tiempo la genera el servidor, no el reloj del ESP32.

La app consulta su sesión cada dos segundos. Cuando observa un `EMPTY` reciente
y no hay una revisión humana pendiente, presenta una pantalla completa con
**Insertar siguiente objeto** y **Finalizar sesión y calcular puntos**. El
primer botón solo cierra el aviso: el ESP32 detecta la inserción con la
balanza. Al reportar `OCCUPIED`, la app espera; al volver a
`EMPTY`, muestra el aviso de nuevo. El cierre de sesión desde la app se rechaza
con `409 MACHINE_NOT_READY` si el último estado no es `EMPTY` reciente. El
servidor también rechaza el cierre con `409 PENDING_OBJECT_REVIEW_REQUIRED`
mientras haya una revisión pendiente. El administrador conserva la liberación
manual de emergencia.

Después de que el usuario finalice, el ESP32 debe volver a consultar
`session-state`; si recibe `IDLE`, no debe iniciar otro ciclo. Al cerrar la
sesión, el backend registra la transacción y calcula los puntos de los objetos
aceptados.

## Respuesta HTTP 200

```json
{
  "event_id": "d2719b5b-86dd-48cf-9f48-eef46a60f6ea",
  "machine_id": "RVM-01",
  "prediction": {
    "model_version": "yolo11n-cls-sha256:<hash>",
    "image_width": 640,
    "image_height": 480,
    "class_id": 0,
    "class_name": "BOTELLA_PLASTICA",
    "confidence": 0.93
  },
  "decision": {
    "status": "ACCEPTED",
    "reason_code": "ACCEPTED",
    "destination": "BOTELLA_PLASTICA",
    "material": "BOTELLA_PLASTICA"
  }
}
```

`prediction` es la clasificación Top-1 de la imagen completa; no contiene
bounding boxes. `decision` es el resultado de combinar la clase y confianza con
el peso y el sensor inductivo.

### Política implementada (provisional)

Todos los pesos son para envases vacíos. Los extremos de cada rango están
incluidos.

| Clase predicha | Rango provisional | Inductivo requerido | Comportamiento |
|---|---:|---|---|
| `BOTELLA_PLASTICA` | 5–100 g | Apagado (`false`) | Aceptar solo con confianza ≥ 0.70, peso dentro del rango e inductivo consistente. |
| `LATA` | 8–40 g | Encendido (`true`) | Aceptar solo con confianza ≥ 0.70, peso dentro del rango e inductivo consistente. |
| `CARTON` | 5–60 g | No se usa para aceptar | Rechazar si el peso confirma la clase; si no, decisión inconclusa. |
| `VIDRIO` | 50–1500 g | No se usa para aceptar | Rechazar si el peso confirma la clase; si no, decisión inconclusa. |

Razones principales:

- `ACCEPTED`: botella o lata dentro de rango y lecturas físicas consistentes.
- `CONFIDENCE_BELOW_MINIMUM`: confianza menor que el mínimo provisional.
- `WEIGHT_OUT_OF_RANGE`: botella/lata fuera del rango.
- `INDUCTIVE_MISMATCH`: inductivo incompatible con botella o lata.
- `MATERIAL_NOT_ACCEPTED`: cartón o vidrio confirmado por su rango.
- `CLASS_WEIGHT_MISMATCH`: cartón o vidrio fuera de su rango; el resultado es
  `INCONCLUSIVE`.
- `UNKNOWN_CLASS`: clase no reconocida por la política actual.

Los estados son `ACCEPTED`, `REJECTED` e `INCONCLUSIVE`. En la demostración,
`REJECTED` e `INCONCLUSIVE` usan el destino lógico `REJECT_BIN`. La política
vigente está en `api/app/services/acceptance_service.py`; debe recalibrarse con
muestras reales antes de considerarla definitiva. Una confianza menor que
`0.70` produce `REJECTED / CONFIDENCE_BELOW_MINIMUM` para cualquier clase.

El modelo solo tiene las cuatro clases indicadas y siempre intenta devolver una
Top-1. No garantiza detectar objetos fuera de esas clases. La demostración
acordada no introduce esos objetos. El llenado de recipientes tampoco forma
parte del flujo actual; se controlará fuera de esta integración.

## Errores HTTP

Un error HTTP **no es una decisión de rechazo del objeto**. No accionar el
recipiente de rechazo basándose solamente en un error de transporte o del
backend; la respuesta de contingencia física segura queda por acordar.
El cuerpo de error usa `detail.code` y `detail.message`; algunas respuestas
`422` incluyen también `detail.errors`.

| HTTP / código | Significado para firmware |
|---|---|
| `401 INVALID_MACHINE_KEY` | Falta la clave o no coincide; revisar aprovisionamiento. |
| `409 EVENT_ID_CONFLICT` | El UUID ya se usó con metadatos o imagen diferentes. No repetir con ese UUID y un cuerpo cambiado. |
| `413 IMAGE_TOO_LARGE` / `IMAGE_DIMENSIONS_TOO_LARGE` | Reducir tamaño/resolución de captura respetando la calidad requerida. |
| `415` | Imagen vacía, inválida, MIME no admitido o MIME distinto del contenido. |
| `422 INVALID_METADATA` | Corregir nombres, tipos, rangos o zona horaria de los metadatos. |
| `422 INVALID_ANONYMOUS_SESSION` | La sesión proporcionada no existe; no usar IDs inventados. |
| `502 VISION_INFERENCE_FAILED` / `VISION_RESULT_IMAGE_MISMATCH` | No hay decisión utilizable; informar fallo operativo y reintentar solo con la misma captura. |
| `503 VISION_UNAVAILABLE` | El proveedor Fog no está disponible. |
| `503 MACHINE_AUTH_NOT_CONFIGURED` | La API no tiene autenticación de máquina configurada. |
| `409 MACHINE_SESSION_NOT_ACTIVE` | No hay una sesión QR activa para reportar el estado de cámara. |
| `409 CAMERA_CONFIRMATION_REQUIRED` | Se envió `EMPTY` por JSON; confirmar con foto en `chamber-image`. |
| `503 CABIN_DETECTION_UNAVAILABLE` | La API no tiene referencias de cabina vacía; no se puede confirmar `EMPTY`. |
| `409 MACHINE_NOT_READY` | El último estado no confirma cámara vacía reciente; no finalizar desde la app ni aceptar el siguiente objeto. |
| `409 PENDING_OBJECT_REVIEW_REQUIRED` | Hay una captura pendiente de confirmación; no finalizar hasta completar o dejar expirar la revisión. |
| `500 PERSISTENCE_ERROR` | No se pudo recuperar o guardar el evento; un reintento debe conservar el mismo UUID y cuerpo. |

## Idempotencia y protección de la máquina

- Para el mismo `event_id`, metadata e imagen, el backend devuelve la decisión
  persistida sin repetir inferencia.
- Si se reutiliza el UUID con otra imagen o con lecturas distintas, devuelve
  `409 EVENT_ID_CONFLICT`.
- Generar un UUID nuevo por cada objeto y no por cada intento HTTP.
- Cuando `MACHINE_API_KEY` está configurada, enviar su valor en
  `X-Machine-Key`. No guardar esa clave en el QR, en el repositorio ni en
  registros de depuración.
- `ALLOW_UNAUTHENTICATED_MACHINES=true` es solo para una red local confiable;
  no usarlo en un despliegue expuesto.
- Para una red no confiable, proteger el transporte con HTTPS y aprovisionar la
  clave de máquina fuera del QR y del repositorio.
- Desde el ESP32, `localhost` apunta al propio ESP32, no al nodo Fog. Usar la
  dirección o nombre de host del nodo Fog alcanzable en la red.
- Por defecto, Compose publica la API en `127.0.0.1:8000`. Para la prueba Wi-Fi
  LAN, configurar `API_BIND_ADDRESS` con la IPv4 Wi-Fi del host y limitar el
  acceso con firewall y clave de máquina; no usar `0.0.0.0` ni publicar el
  puerto en Internet.

## Revisión temporal desde la app QR

La app reserva una máquina mediante un QR fijo con formato
`dumpiot://machine/{machine_id}`. Para usuarios autenticados, la API ofrece
`GET /api/v1/machine-sessions/current`, `POST /api/v1/machine-sessions` y
`POST /api/v1/machine-sessions/{session_id}/finish`; las sesiones expiran a
los treinta minutos. El panel puede liberar sesiones abandonadas mediante
`GET /api/v1/admin/machine-sessions` y
`POST /api/v1/admin/machine-sessions/{session_id}/release`.

El endpoint clásico `POST /api/v1/classifications` sigue siendo inmediato y no
usa sesiones QR. Para solicitar revisión humana, firmware debe utilizar estos
endpoints:

1. `POST /api/v1/classifications/pending` (`X-Machine-Key`, multipart) con las
   partes `machine_session_id` (UUID como texto), `metadata` (JSON) e `image`
   (JPEG o PNG). `metadata.machine_id` debe coincidir con la máquina de la
   sesión activa y `anonymous_session_id` debe ser `null`.
2. La respuesta `202` contiene `pending_id`, `machine_session_id`, `event_id`,
   `expires_at` y la predicción inicial. Reintentar una misma captura retorna
   el mismo objeto pendiente mientras no expire.
3. La app del titular consulta
   `GET /api/v1/machine-sessions/current/pending-object` con su JWT, y descarga
   la foto con
   `GET /api/v1/machine-sessions/current/pending-object/{pending_id}/image`.
   Ambos endpoints requieren la sesión QR activa del mismo usuario.
4. La app envía
   `POST /api/v1/machine-sessions/current/pending-object/{pending_id}/review`
   con JSON `{"material_confirmado":"LATA"}` (clase elegida de las cuatro
   admitidas). La predicción original se conserva; la decisión efectiva se
   calcula usando el material confirmado y las lecturas físicas. La confianza
   original del modelo no se presenta como si midiera la confirmación humana.
5. El firmware consulta
   `GET /api/v1/classifications/pending/{pending_id}?machine_id=RVM-01`
   usando `X-Machine-Key`. La respuesta tiene `status: "PENDING"` y
   `result: null` hasta que el usuario confirme. Al completarse, `result`
   contiene el contrato normal de clasificación, con la predicción original y
   la decisión efectiva.

El tiempo máximo de espera para confirmar la imagen es diez minutos. Un objeto
expirado devuelve `410 PENDING_OBJECT_EXPIRED`; no debe tratarse como rechazo
ni como permiso para aceptar el objeto. Si no llega la confirmación, el
firmware debe mantener el mecanismo en estado seguro y descartar el ciclo según
la contingencia física que acuerde el equipo. Al finalizar la sesión QR, solo
las decisiones efectivas `ACCEPTED` generan puntos; los puntos por objeto salen
de `categorias_material.puntos_otorgados`. Rechazos, resultados inconclusos y
revisiones sin confirmar no generan puntos.

Este almacenamiento temporal es por proceso y solo sirve para un prototipo de
una instancia. No desplegar varias réplicas esperando que compartan la cola;
una siguiente versión necesitaría un almacén compartido y seguro.

Aunque existe `POST /api/v1/recycling/transactions`, firmware no debe llamar
ese endpoint ni enviar puntos. En el flujo QR, el backend enlaza las decisiones
efectivas aceptadas con la identidad, categoría y transacción al finalizar la
sesión, y evita duplicar la acreditación al reintentar el cierre. La ruta
clásica `POST /api/v1/classifications` sigue sin acreditar puntos.

## Pendientes antes de una prueba física completa

1. Probar desde el ESP32 el enlace Wi-Fi LAN y la petición multipart real;
   reservar una IP estable y acordar TLS/firewall y aprovisionamiento de la
   clave antes de usar redes no confiables.
2. Acordar resolución, compresión y calidad de imagen de la cámara.
3. Medir envases vacíos y calibrar rangos de peso, así como el umbral de
   confianza con resultados del modelo.
4. Confirmar el mapeo de `BOTELLA_PLASTICA`, `LATA` y `REJECT_BIN` a los
   actuadores, incluidos los estados físicos de error y la pérdida de conexión.
5. Probar en la máquina los casos aceptados, rechazados, inconclusos, errores
   HTTP y reintentos idempotentes.
6. Calibrar la cámara: reemplazar las referencias por fotos crudas del ESP32 y
   ajustar el umbral con objetos reales (procedimiento en
   [cabin-detection.md](../vision/cabin-detection.md)). Ajustar también la frecuencia de
   reporte y el límite de frescura de quince segundos con mediciones reales.
