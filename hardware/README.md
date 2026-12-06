# Hardware

Diseño físico de la máquina: cableado y modelos 3D.

![Modelo 3D del compartimento electrónico](../docs/assets/img/maquina-3d-compartimento.jpg)

## Contenido

| Archivo | Qué es |
|---|---|
| `esquematico/conexiones.html` | Esquema eléctrico completo, cable por cable. Ábrelo en el navegador |
| `modelos-3d/cabina-reciclaje-v3-parte-1.stl` | Cabina de reciclaje v3, parte 1 de 2 (impresión 3D) |
| `modelos-3d/cabina-reciclaje-v3-parte-2.stl` | Cabina de reciclaje v3, parte 2 de 2 |
| `modelos-3d/dumpy-iot-modelo-3d.zip` | Visor 3D interactivo de la máquina (50 × 35 × 80 cm), con vistas general, frontal y del compartimento de pines |

Para abrir el visor 3D: descomprime el zip, ejecuta `python -m http.server`
dentro de la carpeta y abre `Dumpy+ 3D.html` desde `http://localhost:8000`.

## Componentes

| Componente | Función |
|---|---|
| ESP32-S3-CAM con cámara OV3660 | Controlador y fotos de la cabina |
| Celda de carga 10 kg + HX711 | Peso del objeto |
| Sensor inductivo LJ12A3-4-Z/BX (NPN, 12 V) con diodo 1N5817 | Detección de metal |
| 2 servos MG996R | Servo 1: aceptado / inválido · Servo 2: lata / botella |
| Fuente 12 V 3 A + buck LM2596 a 5 V + capacitor 1000 µF | Alimentación |

## Antes de conectar

- Ajusta el buck a 5,0 V con el multímetro antes de conectarle la ESP32 o los
  servos.
- La franja del diodo va hacia el cable negro del sensor; al revés, los 12 V
  pueden llegar al GPIO 1.
- Para programar por USB, desenchufa la fuente de 12 V de la pared.

Los pines y la configuración del firmware están en
[firmware/README.md](../firmware/README.md).
