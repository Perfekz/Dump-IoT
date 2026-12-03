# RVM - Módulo de clasificación YOLO

## Integración con el backend

El backend importa `YOLOClassifier` y carga `models/best.pt` una vez al
iniciar la API. El clasificador recibe bytes JPEG o PNG y devuelve la clase
Top-1, su ID y su confianza. No decide la aceptación ni asigna puntos; esas
reglas pertenecen al backend y deben combinarse con los sensores.

## Categorías

- BOTELLA_PLASTICA
- CARTON
- LATA
- VIDRIO

El orden debe coincidir con `classes.txt` y con los nombres guardados en
`best.pt`.

## Instalación fuera de Docker

```powershell
pip install -r integration/requirements.txt
```

Las dependencias fijan las ruedas CPU oficiales de PyTorch para evitar
descargar paquetes CUDA innecesarios. Si se despliega posteriormente en un
servidor con GPU NVIDIA, primero se deben elegir las ruedas y el runtime
compatibles con ese entorno.

## Uso

```python
from integration.yolo_classifier import YOLOClassifier

classifier = YOLOClassifier()
result = classifier.predict(image_bytes)
print(result)
```

El resultado contiene `class_id`, `class_name` y `confidence`.

## Modelo

- Modelo: YOLO11n-cls.
- Resolución de inferencia: 320x320.
- Top-1 accuracy reportada en prueba: 77.27%.

## Consideraciones

El modelo clasifica la imagen completa: no genera cajas delimitadoras ni una
clase para objetos desconocidos. La confianza provisional de `0.70` requiere
calibración con el conjunto de validación y pruebas físicas. Una predicción
visual no autoriza por sí sola la aceptación del material.
