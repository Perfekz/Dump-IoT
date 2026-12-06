# Documentación de Dump-IoT

## Guías

- [Ejecución local](guias/ejecucion-local.md): levantar la API, el panel y la
  app móvil paso a paso.

## Arquitectura

- [Contexto técnico](arquitectura/contexto-del-proyecto.md): estado del
  prototipo, flujos, endpoints y pruebas funcionales. Es la referencia
  principal.
- [Diagrama ER](arquitectura/diagrama-er.svg) (fuente editable:
  [diagrama-er.drawio](arquitectura/diagrama-er.drawio)).

## Contratos de la API

- [Firmware ↔ API](contratos/firmware-api-contract.md): secuencia del ESP32,
  peticiones, estado de la cabina, errores y revisión desde la app.
- [Clasificación Fog](contratos/fog-api-contract.md): entrada, respuesta y
  política de aceptación.

## Visión

- [Detección de cabina vacía](vision/cabin-detection.md): algoritmo OpenCV,
  configuración y procedimiento de calibración.
- El clasificador de materiales se documenta en [vision/](../vision/README.md).

## Recursos

- `assets/qr/`: QR de la máquina `RVM-01` en PNG y SVG.
- `assets/img/`: imágenes usadas en los README.

## Histórico

Documentos de etapas anteriores. Se conservan como registro; pueden no
reflejar el estado actual.

- [Propuesta del proyecto (PDF)](historico/propuesta-dump-iot.pdf)
- [Plan de desarrollo](historico/plan-de-desarrollo.md)
- [Guía de trabajo de backend (Persona A)](historico/backend-persona-a.md)
- [Avance y pendientes al 28 de noviembre](historico/avance-y-pendientes-2026-11-28.md)
