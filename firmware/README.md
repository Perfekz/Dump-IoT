# Firmware de la máquina (ESP32-S3)

Firmware MicroPython que controla la máquina: lee la balanza y el sensor
inductivo, toma fotos de la cabina, habla con la API por Wi-Fi y mueve los
servos según la decisión que recibe.

## Archivos

| Archivo | Uso |
|---|---|
| `esp32/main.py` | Programa principal de la máquina |
| `esp32/firmware_config.example.py` | Plantilla de configuración (Wi-Fi, URL de la API, ID y clave de máquina) |
| `esp32/wifi_smoke_test.py` | Prueba inicial: conecta al Wi-Fi y consulta `/health` |

## Requisitos

- ESP32-S3-CAM con PSRAM y cámara OV3660.
- Un firmware MicroPython que incluya los módulos `camera` (clases `Camera`,
  `FrameSize`, `PixelFormat`, `GrabMode`) y `jpeg`. El MicroPython estándar de
  micropython.org no los trae: si `import camera` falla, ese es el problema.
- Una red Wi-Fi con acceso a Internet: el firmware sincroniza la hora por NTP
  al arrancar y no continúa si falla.
- El cableado del [esquemático](../hardware/README.md).

## Configuración

1. Copia `esp32/firmware_config.example.py` como `firmware_config.py` (está
   excluido de Git) y completa:
   - `WIFI_SSID` y `WIFI_PASSWORD`.
   - `FOG_BASE_URL`: la IP del computador que corre la API en la red local,
     por ejemplo `http://192.168.1.100:8000`. Nunca `localhost`.
   - `MACHINE_ID` (`RVM-01`) y `MACHINE_API_KEY`, igual a la del `.env` de la API.
2. Sube `firmware_config.py` y `wifi_smoke_test.py` a la placa (Thonny o
   `mpremote`) y ejecuta la prueba de Wi-Fi.
3. Si responde `/health`, sube `main.py`.

Para exponer la API en la red local y abrir el firewall de Windows, sigue la
sección "Conexión inalámbrica inicial" del
[contrato firmware ↔ API](../docs/contratos/firmware-api-contract.md).

## Pines

| Elemento | GPIO |
|---|---|
| HX711 DT / SCK | 14 / 21 |
| Sensor inductivo (con diodo 1N5817) | 1 |
| Servo 1: aceptado / inválido | 42 |
| Servo 2: lata / botella | 41 |
| Cámara | d0–d7: 11, 9, 8, 10, 12, 18, 17, 16 · XCLK 15 · PCLK 13 · VSYNC 6 · HREF 7 · SDA 4 · SCL 5 |

## Opciones en `main.py`

| Constante | Defecto | Uso |
|---|---|---|
| `USE_QR_SESSION` | `True` | Flujo con sesión QR y revisión en la app |
| `USAR_CAMARA_PARA_VACIO` | `True` | Confirmar la cabina vacía con foto. Con `False` se usa solo la balanza; la API debe tener `CHAMBER_EMPTY_REQUIRES_CAMERA=false` |
| `FACTOR_HX711` | `55.47` | Calibración de la balanza |
| `PESO_DETECTAR_G` | `5.0` | Peso mínimo para iniciar un ciclo |

## Seguridad eléctrica

Para programar por USB, desenchufa la fuente de 12 V de la pared: con la
fuente conectada, la tierra del computador queda unida a la de la máquina. Si
necesitas ver los registros con la máquina alimentada, usa un aislador USB.
