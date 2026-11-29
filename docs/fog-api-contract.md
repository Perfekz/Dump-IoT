# Contrato inicial de entrada Fog

Este contrato permite desarrollar el cliente de máquina y el adaptador de
visión en paralelo. Aún no representa una decisión de aceptación ni crea una
transacción de reciclaje.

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

Los UUID de evento permiten que el backend implemente idempotencia cuando se
añada el repositorio persistente. En esta fase todavía no se guardan ni el
evento ni la imagen.

## Respuesta cuando haya un proveedor de visión

La respuesta contiene únicamente inferencia visual:

```json
{
  "event_id": "d2719b5b-86dd-48cf-9f48-eef46a60f6ea",
  "machine_id": "RVM-01",
  "prediction": {
    "model_version": "yolo11s-v1",
    "image_width": 640,
    "image_height": 480,
    "detections": [
      {
        "class_id": 0,
        "class_name": "BOTELLA_PLASTICA",
        "confidence": 0.93,
        "bbox_xyxy": [120.5, 80.0, 420.2, 390.4]
      }
    ]
  }
}
```

No incluye `accepted` ni `points`: Persona A implementará la decisión de
negocio combinando esta salida con categorías y lecturas físicas.

## Contrato de integración del modelo de visión

El proveedor implementa `VisionProvider.predict(image_bytes: bytes)` y recibe
los bytes originales de una imagen JPEG o PNG ya validada. El adaptador del
modelo es responsable de decodificarla y aplicar el preprocesamiento requerido;
el entrenamiento no se ejecuta durante una petición. La interfaz actual entrega
al proveedor solo la imagen, no la metadata de sensores.

El resultado debe cumplir este contrato:

- `model_version`: texto no vacío que identifica de forma estable los pesos,
  el preprocesamiento y el mapa de clases usados. Debe cambiar cuando cambie
  cualquiera de esos elementos.
- `image_width` y `image_height`: dimensiones de la imagen original recibida,
  no las dimensiones de entrada internas del modelo.
- `detections`: lista vacía si no se detecta ningún objeto; no usar `null`.
- `class_id`: entero no negativo y estable para la versión del modelo.
- `class_name`: etiqueta canónica asociada a `class_id`. El entrenador debe
  entregar el mapa completo entre IDs y nombres.
- `confidence`: número finito entre `0` y `1`. Representa la puntuación de la
  detección; no es una decisión de aceptación ni autoriza puntos.
- `bbox_xyxy`: `[x_min, y_min, x_max, y_max]` en píxeles de la imagen original,
  con origen en la esquina superior izquierda. Debe estar ordenada y dentro de
  las dimensiones originales. Si el modelo entrega coordenadas normalizadas o
  formato `xywh`, el adaptador debe convertirlas antes de responder.

Para cerrar el contrato con el entrenador, se necesita una imagen de prueba y
su JSON esperado, el mapa de clases, la política de filtrado por confianza y
los detalles de preprocesamiento. La versión y el umbral aplicado deben poder
identificarse al revisar una inferencia. Las predicciones simuladas de las
pruebas son solo fixtures de test; nunca se habilitan como proveedor real.

## Estados de esta fase

- `503 VISION_UNAVAILABLE`: comportamiento esperado hasta integrar el
  proveedor. No se guarda imagen ni evento y no se otorgan puntos.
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

La resolución fija de la cámara ESP32 todavía no está acordada, así que por
ahora se validan límites máximos, no una resolución exacta. El servicio
`LocalImageStorage` ya permite guardar una imagen validada con una clave UUID
hexadecimal y escritura atómica. Repetir el mismo evento e imagen es idempotente;
intentar guardar contenido distinto para ese UUID produce un conflicto. Devuelve
la clave relativa, el tipo MIME y el SHA-256, pero es un módulo aislado: el
endpoint aún no lo invoca ni persiste referencias.

## Desarrollo abierto

Para desarrollo en una red local confiable se puede establecer
`ALLOW_UNAUTHENTICATED_MACHINES=true` en el `.env` local. El valor predeterminado
es `false`. No exponer ese modo a Internet ni usarlo en despliegues reales.
Cuando `MACHINE_API_KEY` está configurada, la clave se exige aunque el modo
abierto también esté habilitado.

## Próximo paso de integración

Cuando Persona A acuerde y añada la migración/repository de eventos, la imagen
podrá guardarse en el volumen local Fog y su referencia persistirse junto con
el resultado. No modificar la migración inicial ya aplicada para incorporar
este contrato.

La prueba de integración reproducible está en `api/integration_tests/` y usa
un contenedor PostgreSQL efímero junto con un proveedor de visión simulado.
El runner aplica las migraciones a esa base aislada antes de probar. Actualmente
valida la conexión/migración de PostgreSQL y el recorrido HTTP del endpoint;
cuando Persona A añada la persistencia, se deben extender las aserciones para
verificar el evento guardado, la idempotencia y la referencia de imagen.
Se ejecuta desde la raíz del repositorio:

```powershell
docker compose -p dump-iot-integration -f docker-compose.integration.yml up --build --abort-on-container-exit --exit-code-from api-integration-tests
docker compose -p dump-iot-integration -f docker-compose.integration.yml down --remove-orphans
```
