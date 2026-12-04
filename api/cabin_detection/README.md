# RVM Cabin Detection – OpenCV

## 1. Descripción

Módulo de visión artificial desarrollado en Python y OpenCV para detectar si la cabina de verificación de la máquina recicladora (RVM) se encuentra vacía u ocupada.

Utiliza un método de comparación de imágenes (*Image Difference*), tomando como referencia fotografías de la cabina vacía. No requiere entrenamiento de modelos de Machine Learning.

Su responsabilidad es detectar la presencia de un objeto dentro de la cabina. **No identifica el material ni determina si el objeto debe aceptarse o rechazarse.**

## 2. Ubicación dentro de la arquitectura RVM

Este módulo debe ejecutarse en el **backend Python con FastAPI**, junto con el clasificador YOLO.

No debe cargarse ni ejecutarse directamente en el ESP32 como parte del firmware.

La distribución de responsabilidades es:

| Componente | Responsabilidad |
|---|---|
| ESP32 | Capturar imágenes mediante la cámara y transmitirlas al backend. |
| Backend + OpenCV | Analizar las imágenes y determinar si la cabina está vacía u ocupada. |
| Backend + YOLO | Clasificar el objeto detectado: botella, lata, cartón o vidrio. |
| Backend | Combinar los resultados visuales con los sensores y gestionar la lógica de aceptación o rechazo. |

### Flujo de funcionamiento

1. El ESP32 captura una imagen de la cabina.
2. El ESP32 transmite la imagen al backend.
3. El backend utiliza este módulo para comprobar si la cabina está vacía u ocupada.
4. Si existe un objeto, el backend puede utilizar YOLO para identificar el material.
5. El backend combina la clasificación visual con las lecturas del sensor inductivo y la celda de carga.
6. El backend determina si el objeto puede aceptarse o debe rechazarse.
7. El sistema gestiona el movimiento de los servomotores y espera a que la cabina vuelva a quedar vacía.

**Importante:** OpenCV y YOLO son módulos independientes. La detección de ocupación debe realizarse antes de iniciar la clasificación del objeto y también puede utilizarse para comprobar que la cabina quedó libre después de procesarlo.

## 3. Tecnologías utilizadas

- Python
- OpenCV (`opencv-python`)
- NumPy

No utiliza YOLO ni requiere entrenamiento de redes neuronales.

## 4. Estructura del módulo

```text
cabin_detection_entregable/
│
├── references/
│   ├── cabin_empty_1.jpeg
│   ├── cabin_empty_2.jpeg
│   ├── cabin_empty_3.jpeg
│   └── cabin_empty_4.jpeg
│
├── test_images/
│   ├── botella_en_cabina.jpeg
│   └── lata_en_cabina.jpeg
│
├── cabin_detector.py
├── config.py
├── requirements.txt
└── README.md
```

### Descripción de archivos

- `cabin_detector.py`: contiene la clase `CabinDetector` y el algoritmo de detección.
- `config.py`: contiene las rutas y parámetros de configuración.
- `references/`: almacena las fotografías de referencia de la cabina vacía.
- `test_images/`: contiene imágenes utilizadas para las pruebas.
- `requirements.txt`: dependencias necesarias.

## 5. Instalación

Instalar las dependencias:

```bash
pip install -r requirements.txt
```

## 6. Configuración

Los parámetros principales se encuentran en `config.py`:

```python
IMAGE_THRESHOLD = 25
CHANGE_PERCENT_THRESHOLD = 5.0
BLUR_KERNEL = (5, 5)
```

| Parámetro | Descripción |
|---|---|
| `IMAGE_THRESHOLD` | Diferencia mínima entre píxeles para considerar que existe un cambio. |
| `CHANGE_PERCENT_THRESHOLD` | Porcentaje mínimo de cambio para determinar que la cabina está ocupada. |
| `BLUR_KERNEL` | Tamaño del filtro de suavizado aplicado a las imágenes. |

Los valores actuales son iniciales y pueden ajustarse durante las pruebas físicas de la RVM.

## 7. Funcionamiento del algoritmo

1. Carga todas las imágenes de `references/`.
2. Convierte las imágenes a escala de grises y aplica un filtro Gaussiano.
3. Recibe una imagen nueva desde el backend.
4. Compara la imagen recibida contra cada referencia.
5. Calcula el porcentaje de píxeles que presentan diferencias.
6. Selecciona la referencia con menor porcentaje de cambio.
7. Determina el estado de la cabina según el umbral configurado.

La comparación se realiza contra cada fotografía de referencia, no únicamente contra una imagen promedio.

## 8. Integración con FastAPI

El backend debe crear una instancia de `CabinDetector` al iniciar la aplicación y reutilizarla durante su ejecución.

Ejemplo de uso desde Python:

```python
from cabin_detector import CabinDetector

detector = CabinDetector()

resultado = detector.detect(imagen_bytes)

print(resultado)
```

El método `detect()` admite:

- Una ruta de archivo como `str` o `Path`.
- Una imagen en formato `bytes`, útil para procesar directamente imágenes recibidas mediante FastAPI.

Ejemplo de respuesta:

```json
{
    "estado": "CABINA_OCUPADA",
    "cabina_vacia": false,
    "porcentaje_cambio": 20.89,
    "referencia_mas_parecida": "cabin_empty_2.jpeg"
}
```

### Interpretación de resultados

| Campo | Descripción |
|---|---|
| `estado` | Estado detectado: `CABINA_VACIA` o `CABINA_OCUPADA`. |
| `cabina_vacia` | Valor booleano que indica si la cabina está vacía. |
| `porcentaje_cambio` | Porcentaje de diferencias respecto a la referencia más parecida. |
| `referencia_mas_parecida` | Fotografía de referencia que presentó menor diferencia. |

El backend debe manejar las excepciones de lectura o decodificación de imágenes. Una imagen inválida no debe interpretarse como una cabina vacía.

## 9. Pruebas realizadas

Pruebas iniciales ejecutadas con fotografías capturadas desde la cámara ESP32.

| Imagen | Cambio detectado | Resultado |
|---|---:|---|
| Cabina vacía 1 | 0.00% | CABINA_VACIA |
| Cabina vacía 2 | 0.00% | CABINA_VACIA |
| Cabina vacía 3 | 0.00% | CABINA_VACIA |
| Cabina vacía 4 | 0.00% | CABINA_VACIA |
| Botella en cabina | 20.89% | CABINA_OCUPADA |
| Lata en cabina | 18.24% | CABINA_OCUPADA |

Umbral utilizado: `5.0%`.

Estos resultados corresponden a pruebas iniciales controladas. No representan una medición de precisión general ni garantizan el funcionamiento bajo cualquier condición de iluminación o posición.

## 10. Limitaciones y consideraciones

- La cámara debe mantener una posición fija.
- Las fotografías de referencia deben corresponder a la cabina realmente utilizada.
- Los cambios de iluminación pueden generar falsas detecciones.
- La posición y el tamaño del objeto pueden afectar el porcentaje de cambio.
- El módulo no reconoce materiales ni identifica objetos desconocidos.
- El umbral actual debe calibrarse mediante pruebas físicas adicionales.
- No incorpora todavía estabilización temporal ni confirmación mediante varias capturas consecutivas.

## 11. Responsabilidades de integración

**Equipo de hardware / firmware ESP32:**
- Capturar imágenes de la cámara.
- Transmitir imágenes al backend.
- Mantener una configuración estable de cámara.

**Equipo de backend:**
- Incorporar el módulo en el proyecto FastAPI.
- Inicializar y reutilizar `CabinDetector`.
- Procesar las imágenes recibidas desde el ESP32.
- Coordinar la detección de ocupación con el clasificador YOLO.
- Combinar resultados con los sensores y gestionar la máquina de estados.

## 12. Estado del módulo

**Versión:** 1.0 – Prototipo inicial.

**Estado:** Implementado y probado con cuatro referencias de cabina vacía, una fotografía con botella y una fotografía con lata.

**Objetivo:** Proporcionar al backend una detección básica de ocupación de la cabina como paso previo a la clasificación de materiales mediante YOLO.
