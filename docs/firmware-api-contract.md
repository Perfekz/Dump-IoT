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
- `POST /api/v1/classifications/pending` permite un flujo alternativo para
  pruebas: liga la captura a una sesión QR activa, la muestra temporalmente en
  la app y no devuelve una decisión final hasta que el usuario confirme el
  material.
- El evento, la predicción y la decisión se guardan de forma idempotente por
  `event_id`. El historial administrativo también puede mostrar la decisión.
- La app y el backend permiten reservar por QR una sesión de diez minutos.
- La imagen del flujo pendiente se mantiene en memoria del API por un máximo
  de dos minutos; no es almacenamiento durable y se pierde si el API reinicia.
- El backend conserva el hash de la imagen para detectar reintentos, pero no
  guarda los bytes de la captura; el firmware debe mantenerlos mientras pueda
  necesitar reintentar el mismo evento.
- El endpoint **no crea transacciones de reciclaje ni acredita puntos**.
- La sesión anónima existente no representa todavía una sesión de usuario
  iniciada por QR ni reserva una máquina.
- Los códigos de destino de la respuesta son lógicos. No accionan directamente
  motores, compuertas ni otros actuadores.

## Secuencia esperada en el ESP32

1. Detectar localmente la presencia de un objeto en la cabina. Si no hay objeto,
   esperar; no enviar una solicitud.
2. Obtener una lectura de peso en gramos, el estado inductivo y una captura del
   mismo objeto.
3. Crear un UUID nuevo para ese objeto y conservar juntos el UUID, los
   metadatos y los bytes de la imagen hasta obtener una respuesta definitiva.
4. Si hay una sesión QR activa para la máquina, enviar la captura al endpoint
   pendiente e incluir su `machine_session_id`. Si no se usa el flujo QR,
   puede utilizarse `POST /api/v1/classifications`.
5. Para el flujo pendiente, guardar el `pending_id` de la respuesta y consultar
   periódicamente el resultado usando la misma clave de máquina. Mientras el
   resultado sea `PENDING`, no accionar ningún mecanismo.
6. Cuando el resultado sea `COMPLETED`, interpretar
   `result.decision.status` y `result.decision.destination`. La máquina debe
   mapear los destinos lógicos a sus mecanismos físicos.
7. Si se pierde una respuesta o hay un error de transporte, cualquier reintento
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
- Compose publica por defecto el puerto de API como `8000:8000` en las
  interfaces del host. Para una prueba desde teléfono o ESP32, configurar el
  cliente con la IP LAN del equipo; limitar el acceso con firewall y clave de
  máquina, y no exponer el servicio a redes no confiables.

## Revisión temporal desde la app QR

La app reserva una máquina mediante un QR fijo con formato
`dumpiot://machine/{machine_id}`. Para usuarios autenticados, la API ofrece
`GET /api/v1/machine-sessions/current`, `POST /api/v1/machine-sessions` y
`POST /api/v1/machine-sessions/{session_id}/finish`; las sesiones expiran a
los diez minutos. El panel puede liberar sesiones abandonadas mediante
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

El tiempo máximo de espera es dos minutos. Un objeto expirado devuelve
`410 PENDING_OBJECT_EXPIRED`; no debe tratarse como rechazo ni como permiso
para aceptar el objeto. Si no llega la confirmación, el firmware debe mantener
el mecanismo en estado seguro y descartar el ciclo según la contingencia física
que acuerde el equipo. La revisión no crea transacciones ni asigna puntos.

Este almacenamiento temporal es por proceso y solo sirve para un prototipo de
una instancia. No desplegar varias réplicas esperando que compartan la cola;
una siguiente versión necesitaría un almacén compartido y seguro.

Aunque existe `POST /api/v1/recycling/transactions`, no está enlazado a la
decisión persistida de clasificación ni garantiza idempotencia por
`event_id`. **Firmware no debe llamar ese endpoint ni enviar puntos.** La
integración de decisiones aceptadas con identidad, categoría, transacción
atómica y puntos queda pendiente del backend.

## Pendientes antes de una prueba física completa

1. Confirmar el identificador de máquina, la dirección Fog accesible desde la
   red del ESP32, el binding del puerto, TLS/firewall y aprovisionamiento de la
   clave.
2. Acordar resolución, compresión y calidad de imagen de la cámara.
3. Medir envases vacíos y calibrar rangos de peso, así como el umbral de
   confianza con resultados del modelo.
4. Confirmar el mapeo de `BOTELLA_PLASTICA`, `LATA` y `REJECT_BIN` a los
   actuadores, incluidos los estados físicos de error y la pérdida de conexión.
5. Probar en la máquina los casos aceptados, rechazados, inconclusos, errores
   HTTP y reintentos idempotentes.
