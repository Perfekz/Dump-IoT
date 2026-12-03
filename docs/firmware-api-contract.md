# Contrato de integración firmware ↔ Fog API

**Estado:** contrato de prototipo para la demostración  
**Actualizado:** 3 de diciembre de 2026  
**Destinatarios:** equipo de firmware/ESP32 y equipo de backend

Este documento describe cómo el firmware debe enviar una captura y las
lecturas de la máquina al nodo Fog, y cómo interpretar la respuesta. Los
umbrales y rangos indicados son provisionales; no representan una calibración
final de la máquina.

## Qué está disponible hoy

- `POST /api/v1/classifications` recibe una imagen y sus metadatos, ejecuta
  YOLO11n-cls y devuelve la predicción junto con una decisión de aceptación.
- El evento, la predicción y la decisión se guardan de forma idempotente por
  `event_id`. El historial administrativo también puede mostrar la decisión.
- El backend conserva el hash de la imagen para detectar reintentos, pero no
  guarda los bytes de la captura; el firmware debe mantenerlos mientras pueda
  necesitar reintentar el mismo evento.
- El endpoint **no crea transacciones de reciclaje ni acredita puntos**.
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

Para probar desde MicroPython, copiar `firmware/esp32/wifi_config.example.py`
al ESP32 como `wifi_config.py`, completar allí SSID, contraseña e IP Fog, y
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

1. Detectar localmente la presencia de un objeto en la cabina. Si no hay objeto,
   esperar; no enviar una solicitud.
2. Obtener una lectura de peso en gramos, el estado inductivo y una captura del
   mismo objeto.
3. Crear un UUID nuevo para ese objeto y conservar juntos el UUID, los
   metadatos y los bytes de la imagen hasta obtener una respuesta definitiva.
4. Enviar una solicitud `multipart/form-data` a la API Fog.
5. Si la respuesta es HTTP `200`, interpretar `decision.status` y
   `decision.destination`. La máquina debe mapear los destinos lógicos a sus
   mecanismos físicos.
6. Si se pierde la respuesta o hay un error de transporte, cualquier reintento
   debe usar el mismo UUID, los mismos valores de metadatos y exactamente los
   mismos bytes de imagen. El tiempo de espera, el número de reintentos y la
   acción física de contingencia todavía deben acordarse con el equipo.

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
| `anonymous_session_id` | Entero positivo o `null`; es opcional. Para esta demostración usar `null` mientras no se defina la sesión QR. |

El endpoint no tiene campos para presencia, recipiente lleno ni estado de salud
de sensores. No inventar esos campos ni sustituir una lectura inválida por cero
o `false`. Si el firmware no puede obtener las lecturas, debe detener el ciclo
y tratarlo como una condición operativa local; ese flujo no está definido por
este contrato.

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

## Sesión y puntos: fuera del contrato actual

`POST /api/v1/anonymous-sessions` crea una sesión anónima independiente; no
reserva una máquina ni vincula por sí sola el QR con un usuario. Mientras no se
implemente y pruebe el flujo de sesión QR, firmware debe enviar
`"anonymous_session_id": null`.

Aunque existe `POST /api/v1/recycling/transactions`, no está enlazado a la
decisión persistida de clasificación ni garantiza idempotencia por
`event_id`. **Firmware no debe llamar ese endpoint ni enviar puntos.** La
integración de decisiones aceptadas con identidad, categoría, transacción
atómica y puntos queda pendiente del backend.

## Pendientes antes de una prueba física completa

1. Probar desde el ESP32 el enlace Wi-Fi LAN y la petición multipart real;
   reservar una IP estable y acordar TLS/firewall y aprovisionamiento de la
   clave antes de usar redes no confiables.
2. Acordar resolución, compresión y calidad de imagen de la cámara.
3. Medir envases vacíos y calibrar rangos de peso, así como el umbral de
   confianza con resultados del modelo.
4. Confirmar el mapeo de `BOTELLA_PLASTICA`, `LATA` y `REJECT_BIN` a los
   actuadores, incluidos los estados físicos de error y la pérdida de conexión.
5. Diseñar la sesión exclusiva por QR y vincularla de manera segura con la
   clasificación y futura transacción de puntos.
6. Probar en la máquina los casos aceptados, rechazados, inconclusos, errores
   HTTP y reintentos idempotentes.
