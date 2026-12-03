# Contrato de clasificación Fog

Este contrato permite desarrollar el cliente de máquina y el adaptador de
visión en paralelo. El endpoint devuelve una decisión de aceptación provisional,
pero todavía no crea una transacción de reciclaje ni asigna puntos.

## Petición

`POST /api/v1/classifications` como `multipart/form-data`:

- `metadata`: JSON con `event_id`, `machine_id`, `weight_g`,
  `metal_detected`, `captured_at` y `anonymous_session_id` opcional.
- `image`: archivo JPEG o PNG.
- `X-Machine-Key`: obligatorio cuando `MACHINE_API_KEY` está configurada.

Ejemplo de metadata:

```json
{
  "event_id": "d2719b5b-86dd-48cf-9f48-eef46a60f6ea",
  "machine_id": "RVM-01",
  "weight_g": 12.5,
  "metal_detected": false,
  "captured_at": "2026-11-28T17:00:00-05:00",
  "anonymous_session_id": null
}
```

Los UUID de evento se guardan en PostgreSQL al completar una inferencia. El
backend conserva lecturas, predicción, versión del modelo y un hash de la
petición para aplicar idempotencia; no guarda la imagen.

## Respuesta de inferencia y decisión

La respuesta contiene la inferencia visual y la decisión evaluada con las
lecturas de peso e inductivo:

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

`decision.status` puede ser `ACCEPTED`, `REJECTED` o `INCONCLUSIVE`.
`decision.destination` es un código lógico de destino, no una instrucción
eléctrica directa para los actuadores. Aun cuando el estado sea `ACCEPTED`, este
endpoint no crea una transacción ni otorga puntos; eso queda para una integración
posterior con sesión, categoría e idempotencia transaccional.

## Contrato de integración del modelo de visión

El proveedor implementa `VisionProvider.predict(image_bytes: bytes)` y recibe
los bytes originales de una imagen JPEG o PNG ya validada. El adaptador del
modelo es responsable de decodificarla y aplicar el preprocesamiento requerido;
el entrenamiento no se ejecuta durante una petición. La interfaz actual entrega
al proveedor solo la imagen, no la metadata de sensores.

El resultado debe cumplir este contrato:

- `model_version`: identificador SHA-256 derivado de los pesos, el mapa de
  clases y la configuración.
- `image_width` y `image_height`: dimensiones de la imagen original recibida,
  no las dimensiones de entrada internas del modelo.
- `class_id`: entero no negativo correspondiente al índice de la clase en
  `integration/classes.txt`.
- `class_name`: etiqueta canónica asociada a `class_id`.
- `confidence`: número finito entre `0` y `1` para la clase Top-1. No es una
  decisión de aceptación ni autoriza puntos.

YOLO11n-cls clasifica la imagen completa: no devuelve cajas delimitadoras ni
objetos múltiples. El proveedor carga `best.pt` una vez al iniciar la API,
convierte los bytes validados a RGB y ejecuta el modelo con `IMAGE_SIZE=320`.

El umbral `0.70` y los rangos de peso siguen siendo provisionales; deben
reemplazarse tras evaluar inferencias y pesar muestras vacías del prototipo. El
endpoint combina clase, confianza, peso e inductivo y persiste la decisión junto
con la inferencia para que los reintentos del mismo evento devuelvan el mismo
resultado. Los errores de inferencia se propagan y no se convierten en una
respuesta con forma de éxito. Las predicciones simuladas de pruebas son
fixtures exclusivos de test; no se habilitan como proveedor real.

## Estados de esta fase

- `503 VISION_UNAVAILABLE`: no se configuró el proveedor. En Compose se
  configura el modelo por defecto; si `VISION_MODEL_PATH` apunta a un archivo
  inexistente, la API falla al iniciar en vez de aceptar solicitudes sin visión.
- `502 VISION_INFERENCE_FAILED`: el clasificador no pudo producir una
  inferencia para la imagen.
- `409 EVENT_ID_CONFLICT`: el UUID ya existe pero los metadatos o la imagen no
  coinciden con la petición original.
- `500 PERSISTENCE_ERROR`: el proveedor clasificó, pero el evento no se pudo
  guardar.
- `401 INVALID_MACHINE_KEY`: falta una clave válida si se configuró
  `MACHINE_API_KEY`.
- `503 MACHINE_AUTH_NOT_CONFIGURED`: no se proporcionó clave y no se habilitó
  el modo abierto de desarrollo.
- `413`: archivo demasiado grande (máximo 8 MiB) o imagen con demasiados
  píxeles.
- `415`: archivo vacío, inválido o formato no soportado.
- `422 INVALID_METADATA`: metadata JSON inválida o campos no válidos.

El máximo actual es 8 MiB y 20 megapíxeles. Solo se aceptan JPEG y PNG. Estos
límites son de transporte/validación inicial y pueden ajustarse tras medir las
capturas reales de la cámara.

## Módulo de aceptación en prototipo

`api/app/services/acceptance_service.py` evalúa la decisión que devuelve el
endpoint. Como valores iniciales para envases vacíos usa estos rangos estimados:

| Clase | Peso provisional (g) | Resultado en la demostración |
|---|---:|---|
| `BOTELLA_PLASTICA` | 5–100 | Candidata; requiere confianza mínima y sensor inductivo apagado |
| `LATA` | 8–40 | Candidata; requiere confianza mínima y sensor inductivo encendido |
| `CARTON` | 5–60 | Rechazo si el peso confirma la clase; inconcluso si no |
| `VIDRIO` | 50–1500 | Rechazo si el peso confirma la clase; inconcluso si no |

El mínimo de confianza `0.70` y los rangos de peso son provisionales. Las
contradicciones y las clases no aceptadas se dirigen al destino lógico
`REJECT_BIN`. La decisión se persiste en el evento; la creación de una
transacción aceptada y el otorgamiento de puntos siguen pendientes.

La resolución fija de la cámara ESP32 todavía no está acordada, así que por
ahora se validan límites máximos, no una resolución exacta. El servicio
`LocalImageStorage` permite guardar una imagen validada fuera de PostgreSQL,
pero el endpoint no lo invoca todavía.

El contenedor de API usa el contexto raíz para incluir `integration/`. El
`VISION_MODEL_PATH` predeterminado en Compose es
`/app/integration/models/best.pt`; si falta el modelo o no coincide su mapa de
clases, el servicio no inicia silenciosamente sin visión. Las dependencias
Docker fijan las ruedas CPU oficiales de PyTorch para evitar descargar los
paquetes CUDA de NVIDIA; para aprovechar una GPU se debe revisar e instalar el
runtime correspondiente al hardware de despliegue.

## Desarrollo abierto

Para desarrollo en una red local confiable se puede establecer
`ALLOW_UNAUTHENTICATED_MACHINES=true` en el `.env` local. El valor predeterminado
es `false`. No exponer ese modo a Internet ni usarlo en despliegues reales.
Cuando `MACHINE_API_KEY` está configurada, la clave se exige aunque el modo
abierto también esté habilitado.

## Persistencia e historial de máquina

Después de una inferencia exitosa, el evento, la decisión y el resultado se
persisten de manera idempotente.
El endpoint `GET /api/v1/admin/machine-history` permite consultar eventos,
incluida su decisión, y filtrar por máquina y fechas; requiere JWT con rol
`admin`. Los eventos previos a esta migración pueden tener `decision: null`.
No almacena imágenes ni crea transacciones o otorga puntos. La migración nueva
añade la decisión al historial de clasificaciones; la migración inicial
aplicada no se modifica.

La prueba de integración reproducible está en `api/integration_tests/` y usa
un contenedor PostgreSQL efímero. Comprueba una inferencia de humo del modelo
real y luego ejercita el endpoint con un proveedor simulado para validar el
evento guardado. El runner aplica las migraciones a esa base aislada antes de
probar. Las pruebas unitarias también verifican idempotencia y conflicto cuando
un UUID se reutiliza con contenido distinto.
Se ejecuta desde la raíz del repositorio:

```powershell
docker compose -p dump-iot-integration -f docker-compose.integration.yml up --build --abort-on-container-exit --exit-code-from api-integration-tests
docker compose -p dump-iot-integration -f docker-compose.integration.yml down --remove-orphans
```
