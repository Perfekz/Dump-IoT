# Detección de cabina vacía con cámara (OpenCV)

**Actualizado:** 4 de diciembre de 2026  
**Código:** `api/app/vision/cabin/`  
**Autor del algoritmo:** Erick Hou (prototipo inicial en `api/cabin_detection/`,
ahora integrado en la API)

## 1. Qué hace

Compara una foto de la cabina con fotografías de referencia de la cabina vacía
y responde si está **vacía** u **ocupada**. No identifica el material ni decide
si el objeto se acepta; eso lo hacen YOLO y la política de aceptación.

En el flujo QR, la API registra `EMPTY` **solo** cuando la cámara y la balanza
coinciden en que no hay objeto. Cualquier desacuerdo, imagen inválida o falla
del detector deja la cabina como `OCCUPIED` o sin cambio, nunca como vacía.

## 2. Ubicación en la arquitectura

| Componente | Responsabilidad |
|---|---|
| ESP32 | Lee la balanza y, cuando lee vacío, toma una foto y la envía a la API. |
| API + OpenCV | Compara la foto con las referencias y registra `EMPTY` u `OCCUPIED`. |
| API + YOLO | Clasifica el objeto (botella, lata, cartón o vidrio). |
| App | Muestra "continuar / finalizar" solo con un `EMPTY` de menos de 15 s. |

Estructura del módulo:

```text
api/app/vision/cabin/
├── __init__.py
├── detector.py      # CabinDetector, configuración y resultado
├── captures.py      # guardado opcional de fotos para calibración
├── cli.py           # herramienta de calibración por línea de comandos
└── references/      # fotos de la cabina vacía (cabin_empty_*.jpeg)
```

El detector se crea una vez al iniciar la API (`app.state.cabin_detector`). Si
no hay referencias válidas, la API arranca igual, pero el endpoint de cámara
responde `503 CABIN_DETECTION_UNAVAILABLE` y nunca se confirma `EMPTY`.

## 3. Endpoint

```text
POST /api/v1/machines/{machine_id}/chamber-image
X-Machine-Key: {clave de máquina}
Content-Type: multipart/form-data
```

| Parte | Contenido |
|---|---|
| `sensor_ocupado` | `true` o `false`: lo que indica la balanza u otro sensor local. |
| `image` | Foto JPEG o PNG de la cabina (mismos límites que la clasificación: 8 MiB, 20 MP). |

Respuesta `200`:

```json
{
  "machine_id": "RVM-01",
  "estado_sesion": "ACTIVE",
  "id_sesion_maquina": "2e0c0189-2821-4ee2-9fb5-719875c76513",
  "estado_camara": "EMPTY",
  "fecha_estado_camara": "2026-12-04T16:40:02.512Z",
  "sensor_ocupado": false,
  "deteccion_camara": {
    "estado": "EMPTY",
    "porcentaje_cambio": 1.37,
    "umbral_porcentaje": 5.0,
    "referencia_mas_parecida": "cabin_empty_2.jpeg"
  }
}
```

`estado_camara` es lo que quedó registrado (combinación de cámara y sensor);
`deteccion_camara.estado` es solo la opinión de la cámara.

| Cámara | `sensor_ocupado` | Estado registrado |
|---|---|---|
| vacía | `false` | `EMPTY` |
| vacía | `true` | `OCCUPIED` |
| ocupada | `false` | `OCCUPIED` (objeto liviano o cambio de iluminación) |
| ocupada | `true` | `OCCUPIED` |

Errores: `401 INVALID_MACHINE_KEY`, `409 MACHINE_SESSION_NOT_ACTIVE`,
`413`/`415` por imagen inválida y `503 CABIN_DETECTION_UNAVAILABLE`.

Con `CHAMBER_EMPTY_REQUIRES_CAMERA=true` (por defecto),
`POST /machines/{machine_id}/chamber-state` rechaza `EMPTY` con
`409 CAMERA_CONFIRMATION_REQUIRED`; `OCCUPIED` por JSON sigue permitido.

## 4. Algoritmo

1. Carga todas las imágenes de `references/` y las lleva al tamaño de la
   primera.
2. Convierte a escala de grises y aplica un desenfoque gaussiano.
3. Para cada referencia: diferencia absoluta, umbral por píxel y apertura
   morfológica 3×3 para quitar ruido.
4. Toma la referencia con menor porcentaje de píxeles distintos.
5. Si ese porcentaje es mayor o igual al umbral, la cabina está ocupada.

Con `CABIN_NORMALIZE_BRIGHTNESS=true`, antes del paso 3 se ajustan el brillo y
el contraste de la foto a los de cada referencia. Está desactivado por defecto
hasta validarlo con fotos reales de objetos (ver sección 6).

## 5. Configuración (variables de entorno de la API)

| Variable | Defecto | Descripción |
|---|---|---|
| `CHAMBER_EMPTY_REQUIRES_CAMERA` | `true` | Solo la cámara puede confirmar `EMPTY`. `false` vuelve al reporte JSON (pruebas sin cámara). |
| `CABIN_REFERENCE_DIR` | referencias incluidas | Carpeta con las fotos de la cabina vacía. |
| `CABIN_PIXEL_THRESHOLD` | `25` | Diferencia mínima de gris (0–255) para contar un píxel como cambiado. |
| `CABIN_CHANGE_PERCENT_THRESHOLD` | `5.0` | Porcentaje de píxeles cambiados desde el cual la cabina está ocupada. |
| `CABIN_BLUR_KERNEL` | `5` | Tamaño (impar) del desenfoque gaussiano. |
| `CABIN_NORMALIZE_BRIGHTNESS` | `false` | Compensar la exposición automática de la cámara. |
| `CABIN_CAPTURE_DIR` | vacío | Si se define, guarda cada foto recibida para calibrar. |

## 6. Estado de calibración — leer antes de la prueba física

Las pruebas del prototipo inicial reportaban 0.00 % para las cuatro
referencias, pero eso compara cada foto **consigo misma**. Al comparar cada
referencia vacía solo contra las otras tres (como pasará con cualquier foto
nueva), el resultado es:

| Referencia | Cambio sin normalizar | Con `CABIN_NORMALIZE_BRIGHTNESS=true` |
|---|---:|---:|
| `cabin_empty_1.jpeg` | 34.72 % | 19.49 % |
| `cabin_empty_2.jpeg` | 29.08 % | 17.48 % |
| `cabin_empty_3.jpeg` | 34.40 % | 18.76 % |
| `cabin_empty_4.jpeg` | 29.08 % | 13.88 % |

Las cuatro quedan **muy por encima del umbral de 5 %** y por encima de lo que
se midió con la botella (20.89 %) y la lata (18.24 %). Con las referencias y el
umbral actuales, la cámara marcará casi todas las fotos reales como ocupadas:
la máquina no se bloqueará en un estado inseguro, pero la app no mostrará el
botón de finalizar.

Causas observadas:

- El desplazamiento entre fotos es de 2 px o menos; no es un problema de
  encuadre.
- El brillo medio varía entre 110 y 148 de una foto vacía a otra: la cámara
  ajusta la exposición sola.
- Las referencias 1 y 3 muestran un "fantasma" semitransparente del panel azul
  (movimiento o doble exposición al capturar).
- Las referencias miden 765–768 × 570–574 px, distinto entre sí y distinto de
  la captura VGA (640 × 480) del firmware: parecen recortes o capturas de
  pantalla, no fotos crudas del ESP32.
- Las imágenes de prueba con botella y lata mencionadas en el informe original
  (`test_images/`) no están en el repositorio.

Para verificarlo en cualquier momento:

```powershell
docker compose exec api python -m app.vision.cabin.cli --evaluate-references
```

### Procedimiento de calibración recomendado

1. En `.env`, define `CABIN_CAPTURE_DIR=/app/cabin_captures` y reinicia la API
   (`docker compose up -d api`). Las fotos se guardan en
   `vision/cabin_captures/` del repositorio (ignorada por Git).
2. Con una sesión QR activa y la cabina vacía, deja el firmware funcionando unos
   minutos y en distintas condiciones de luz. Cada foto se guarda con su
   porcentaje en el nombre.
3. Elige 4–8 fotos **crudas del ESP32** de la cabina vacía que cubran esas
   condiciones y reemplaza las de `api/app/vision/cabin/references/`.
4. Ejecuta `--evaluate-references`: todas deberían quedar con margen por debajo
   del umbral.
5. Coloca botellas y latas reales (incluidas las más pequeñas y livianas) y
   revisa sus porcentajes en las capturas guardadas o con
   `python -m app.vision.cabin.cli --image <foto>`.
6. Elige `CABIN_CHANGE_PERCENT_THRESHOLD` entre el máximo de las vacías y el
   mínimo de las ocupadas. Si no se separan, prueba
   `CABIN_NORMALIZE_BRIGHTNESS=true` y, en el firmware, fijar exposición y
   balance de blancos de la cámara si la biblioteca lo permite.
7. Quita `CABIN_CAPTURE_DIR` al terminar.

Mientras la calibración no esté hecha, se puede seguir probando el resto del
flujo con `CHAMBER_EMPTY_REQUIRES_CAMERA=false` en la API y
`USAR_CAMARA_PARA_VACIO = False` en el firmware (solo balanza).

## 7. Limitaciones

- La cámara debe mantenerse fija; cualquier cambio de posición exige nuevas
  referencias.
- Los cambios de iluminación y la exposición automática generan falsos
  "ocupado".
- Un objeto muy parecido al fondo, pequeño o en una zona oscura puede quedar
  bajo el umbral; por eso la balanza sigue siendo obligatoria.
- No hay confirmación con varias fotos consecutivas; cada reporte usa una sola
  foto. La frescura de 15 s del estado limita el impacto de un error aislado.
- Las fotos no se guardan salvo que `CABIN_CAPTURE_DIR` esté configurado.
