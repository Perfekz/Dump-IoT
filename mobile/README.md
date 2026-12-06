# App móvil

App para usuarios en React Native con Expo SDK 58. Permite escanear el QR de la
máquina, confirmar el material de cada objeto, finalizar la sesión, ver el
historial y canjear premios. También funciona sin cuenta, con una sesión
anónima.

```text
mobile/
├── App.js           Navegación principal
└── src/
    ├── screens/     Pantallas (escáner, inicio, historial, premios, perfil…)
    ├── components/  Componentes compartidos
    ├── services/    Cliente de la API y sesiones de máquina
    └── theme.js     Colores y estilos
```

## Opción A: ejecución local

Requisitos: Node.js 22 o superior y Expo Go en el teléfono (o un emulador).
El teléfono y el computador deben estar en la misma red.

```bash
cd mobile
npm install
npm start
```

Configura la API en `mobile/.env` con la IP del computador en la red local
(no `localhost`); en el emulador Android usa `10.0.2.2`:

```dotenv
EXPO_PUBLIC_API_URL=http://192.168.1.100:8000
```

Expo detecta el host al iniciar con `--lan`. Para fijarlo a mano, usa
`mobile/.env.local` (no `mobile/.env`):

```dotenv
REACT_NATIVE_PACKAGER_HOSTNAME=192.168.1.100
```

## Opción B: contenedor Expo

El servicio usa el perfil `mobile`, así que no arranca con el resto:

```bash
docker compose --profile mobile up --build
```

Antes, configura en el `.env` de la raíz la IP del computador que ejecuta
Docker:

```dotenv
MOBILE_API_URL=http://192.168.1.100:8000
REACT_NATIVE_PACKAGER_HOSTNAME=192.168.1.100
```

Abre Expo Go y escanea el QR que muestra Expo. Los puertos publicados son
`8081`, `19000`, `19001` y `19002`.

## QR de la máquina

El QR de `RVM-01` (`dumpiot://machine/RVM-01`) está en
[`docs/assets/qr/`](../docs/assets/qr/qr-maquina-RVM-01.png).

Guía completa paso a paso: [ejecución local](../docs/guias/ejecucion-local.md).
