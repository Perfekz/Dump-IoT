<div align="center">

# Dump-IoT

**Máquina expendedora inversa de reciclaje con visión por computadora.**
Pesa, detecta metal y fotografía cada envase; un modelo YOLO identifica el
material, la máquina lo clasifica en su contenedor y el usuario gana puntos
desde la app.

![ESP32-S3](https://img.shields.io/badge/ESP32--S3-MicroPython-2C2D72?logo=micropython&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![YOLO11](https://img.shields.io/badge/YOLO11n--cls-Ultralytics-111F68)
![OpenCV](https://img.shields.io/badge/OpenCV-4.12-5C3EE8?logo=opencv&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Expo](https://img.shields.io/badge/Expo-SDK%2058-000020?logo=expo&logoColor=white)
![React](https://img.shields.io/badge/React-Vite-61DAFB?logo=react&logoColor=black)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
[![Licencia: MIT](https://img.shields.io/badge/Licencia-MIT-yellow.svg)](LICENSE)

<img src="docs/assets/img/maquina-3d-general.jpg" alt="Modelo 3D de la máquina Dump-IoT con sus componentes etiquetados" width="820">

<sub>Modelo 3D de la máquina (50 × 35 × 80 cm). Más vistas en <a href="hardware/README.md">hardware/</a>.</sub>

</div>

---

## Demostración

<!--
  CÓMO AGREGAR EL VIDEO
  Opción A (se reproduce dentro del README): en github.com, edita este archivo,
  arrastra el .mp4 (máx. 10 MB en cuentas gratuitas) a esta línea y GitHub
  pegará un enlace https://github.com/user-attachments/assets/... Deja ese
  enlace solo en su propia línea y borra el aviso de abajo.
  Opción B (YouTube): reemplaza el aviso por
  [![Video de Dump-IoT](https://img.youtube.com/vi/ID_DEL_VIDEO/maxresdefault.jpg)](https://www.youtube.com/watch?v=ID_DEL_VIDEO)
-->

[![Video de Dump-IoT](https://img.youtube.com/vi/XTXZFWkMDng/hqdefault.jpg)](https://www.youtube.com/watch?v=XTXZFWkMDng)

## Cómo funciona

1. **Escanear.** El usuario escanea el QR de la máquina (`RVM-01`) con la app y
   la máquina queda reservada para él. También puede usarla sin cuenta, con
   una sesión anónima.
2. **Insertar.** Deposita un envase en la cabina. La balanza detecta el peso,
   el sensor inductivo indica si es metálico y la cámara toma una foto.
3. **Clasificar.** La API identifica el material con YOLO11n-cls y aplica las
   reglas de aceptación (material, peso y confianza).
4. **Confirmar.** El usuario ve la foto en la app y confirma o corrige el
   material.
5. **Separar.** Los servos llevan el objeto al contenedor de latas, al de
   botellas o al de rechazo. La cámara confirma que la cabina quedó vacía.
6. **Sumar puntos.** Al finalizar la sesión se acreditan los puntos de los
   objetos aceptados, que luego se canjean por premios.

## Arquitectura

```mermaid
flowchart LR
    subgraph maquina["Máquina"]
        sensores["Balanza HX711<br/>Sensor inductivo<br/>Cámara OV3660"]
        esp["ESP32-S3<br/>MicroPython"]
        servos["Servos MG996R"]
        sensores --> esp --> servos
    end

    subgraph fog["Servidor Fog (Docker)"]
        api["API FastAPI"]
        yolo["YOLO11n-cls<br/>material"]
        cv["OpenCV<br/>cabina vacía"]
        db[("PostgreSQL")]
        api --> yolo
        api --> cv
        api --> db
    end

    app["App móvil<br/>Expo"]
    panel["Panel admin<br/>React + Vite"]

    esp -- "foto, peso, metal" --> api
    api -- "decisión" --> esp
    app -- "QR, confirmación, puntos" --> api
    panel -- "categorías, premios, historial" --> api
```

El ESP32 y el servidor Fog se comunican por Wi-Fi dentro de la red local. La
API nunca acciona los servos directamente: devuelve una decisión y el firmware
decide el movimiento.

## Estructura del repositorio

```text
Dump-IoT/
├── api/             API FastAPI, migraciones Alembic, pruebas y detector de cabina
├── web-admin/       Panel administrativo (React + Vite)
├── mobile/          App para usuarios (React Native + Expo)
├── firmware/esp32/  Firmware MicroPython de la máquina
├── vision/          Clasificador YOLO11n-cls y pesos del modelo
├── hardware/        Esquemático de conexiones y modelos 3D de la cabina
└── docs/            Guías, arquitectura, contratos de API e histórico
```

| Componente | Tecnología | Documentación |
|---|---|---|
| API y base de datos | FastAPI, SQLAlchemy, Alembic, PostgreSQL 16 | [api/](api/README.md) |
| Panel administrativo | React 18, Vite | [web-admin/](web-admin/README.md) |
| App móvil | React Native, Expo SDK 58 | [mobile/](mobile/README.md) |
| Firmware | MicroPython en ESP32-S3-CAM | [firmware/](firmware/README.md) |
| Visión | YOLO11n-cls (Ultralytics), OpenCV | [vision/](vision/README.md) |
| Hardware | ESP32-S3, HX711, LJ12A3-4-Z/BX, MG996R | [hardware/](hardware/README.md) |

## Inicio rápido

Requisitos: Docker Desktop, Node.js 22 y Expo Go en el teléfono.

```bash
cp .env.example .env            # define JWT_SECRET_KEY (32+ caracteres) y MACHINE_API_KEY
docker compose up -d --build db api web-admin
docker compose exec api python -m alembic upgrade head
docker compose exec api python -m app.bootstrap_admin
```

- API: <http://localhost:8000/health> · Swagger: <http://localhost:8000/docs>
- Panel administrativo: <http://localhost:5173>

Siguientes pasos:

- App en el teléfono: [mobile/README.md](mobile/README.md) y la
  [guía de ejecución local](docs/guias/ejecucion-local.md).
- Conectar el ESP32: [firmware/README.md](firmware/README.md).
- Todos los flujos y pruebas: [contexto técnico](docs/arquitectura/contexto-del-proyecto.md).

## Documentación

| Documento | Contenido |
|---|---|
| [Guía de ejecución local](docs/guias/ejecucion-local.md) | Paso a paso para levantar el panel y la app |
| [Contexto técnico](docs/arquitectura/contexto-del-proyecto.md) | Estado del prototipo, flujos y pruebas funcionales |
| [Contrato firmware ↔ API](docs/contratos/firmware-api-contract.md) | Secuencia del ESP32, peticiones y errores |
| [Contrato de clasificación Fog](docs/contratos/fog-api-contract.md) | Entrada, respuesta y política de aceptación |
| [Detección de cabina vacía](docs/vision/cabin-detection.md) | Algoritmo OpenCV y procedimiento de calibración |
| [Índice completo](docs/README.md) | Toda la documentación, incluido el histórico |

## Estado del proyecto

Prototipo académico en desarrollo. El software está integrado de punta a punta
y probado con pruebas automáticas y simulación; la validación en la máquina
física está en curso.

- [x] API con sesiones QR y anónimas, revisión humana, puntos y premios
- [x] Clasificación YOLO y reglas de aceptación provisionales
- [x] Panel administrativo y app móvil
- [x] Firmware con balanza, sensor inductivo, cámara y servos
- [x] Balanza HX711 calibrada
- [ ] Calibrar la detección de cabina vacía: las 11 referencias actuales
      todavía superan el umbral entre sí
      ([procedimiento](docs/vision/cabin-detection.md))
- [ ] Ajustar los rangos de peso y la confianza mínima con muestras reales
- [ ] Prueba completa del flujo de usuario en la máquina física

## Equipo

Proyecto de **Desarrollo de Software VIII**, Facultad de Ingeniería de Sistemas
Computacionales, Universidad Tecnológica de Panamá. Grupo 1GS131, profesor
José Chirú.

- Erick Hou
- Genesis Luo
- Guillermo Mas
- Shirley Wen
- Jessica Zheng

## Licencia

Distribuido bajo la [licencia MIT](LICENSE).
