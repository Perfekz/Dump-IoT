# Guía local: panel administrativo y app móvil

Esta guía levanta PostgreSQL, la API y el panel administrativo con Docker
Compose, y ejecuta la app móvil con Expo Go. El panel y la app móvil usan la
misma API, así que inicia primero los servicios de Docker.

Para el estado actual de los flujos, pruebas de QR/puntos y limitaciones,
consulta el [contexto técnico del proyecto](../arquitectura/contexto-del-proyecto.md).

## Requisitos

- Docker Desktop instalado y en ejecución.
- Node.js 22 o superior y npm.
- Expo Go en el teléfono, si vas a probar la app en un dispositivo físico.
- Para el teléfono: computadora y teléfono conectados a la misma red Wi-Fi.

Ejecuta los comandos de Docker desde la raíz del repositorio. Los comandos de
npm se ejecutan en la carpeta indicada.

## 1. Configura el entorno local

En PowerShell, desde la raíz del repositorio:

```powershell
Copy-Item .env.example .env
notepad .env
```

En `.env`, configura `JWT_SECRET_KEY` con un valor aleatorio de al menos 32
caracteres. No uses una contraseña real de otros servicios ni compartas o
subas este archivo al repositorio.

Para el panel servido por Docker, configura también:

```dotenv
VITE_API_URL=http://api:8000
```

Ese nombre (`api`) permite que el contenedor del panel encuentre la API dentro
de la red de Docker Compose. Si después ejecutas el panel directamente en
Windows, usa `http://localhost:8000` en su lugar.

## 2. Inicia la base de datos, la API y el panel

Desde la raíz del repositorio:

```powershell
docker compose up -d --build db api web-admin
docker compose ps
```

Espera a que PostgreSQL y la API estén activos. Aplica las migraciones:

```powershell
docker compose exec api python -m alembic upgrade head
```

Comprueba que la API responde abriendo <http://localhost:8000/health>. Debe
mostrar `{"status":"ok"}`.

## 3. Crea el administrador inicial

Solo hace falta crear el administrador una vez. Ejecuta el comando y completa
las preguntas en la terminal:

```powershell
docker compose exec api python -m app.bootstrap_admin
```

El comando solicita nombre, correo y una contraseña de al menos 8 caracteres.
No hay credenciales iniciales predeterminadas. Si ya existe una cuenta con ese
correo, el comando no la reemplaza.

## 4. Abre el panel administrativo

Visita <http://localhost:5173> e inicia sesión con el correo y la contraseña
del administrador que creaste. La documentación interactiva de la API está en
<http://localhost:8000/docs>.

## 5. Prepara la app móvil para el teléfono

1. Obtén la dirección IPv4 de la interfaz Wi-Fi de la computadora:

   ```powershell
   ipconfig
   ```

   Usa la dirección IPv4 de **Wi-Fi**, no la de WSL, Ethernet virtual u otra
   interfaz. Por ejemplo, si la dirección es `192.168.0.17`, la URL de la API
   será `http://192.168.0.17:8000`.

2. Crea o edita `mobile/.env` y sustituye la IP de ejemplo por la dirección
   actual de tu computadora:

   ```dotenv
   EXPO_PUBLIC_API_URL=http://192.168.0.17:8000
   ```

   Expo detecta automáticamente el host al iniciar con `--lan`. Si necesitas
   fijarlo manualmente, configura esta variable en `mobile/.env.local`, no en
   `mobile/.env`:

   ```dotenv
   REACT_NATIVE_PACKAGER_HOSTNAME=192.168.0.17
   ```

   No uses `localhost` como dirección de la API en un teléfono físico:
   apuntaría al propio teléfono, no a la computadora.

3. En una segunda ventana de PowerShell, instala las dependencias e inicia
   Expo:

   ```powershell
   Set-Location mobile
   npm install
   npx expo start --lan
   ```

4. Abre Expo Go en el teléfono y escanea el código QR que aparece en la
   terminal. Mantén esa terminal abierta mientras uses la app.

Permite el acceso de Node.js o de Expo a través del firewall de Windows si la
red lo solicita. Si cambia la IP de la computadora, actualiza `mobile/.env` y
reinicia Expo.

### Emuladores

- **Emulador Android:** usa `EXPO_PUBLIC_API_URL=http://10.0.2.2:8000`.
- **Simulador iOS en macOS:** normalmente usa `EXPO_PUBLIC_API_URL=http://localhost:8000`.

La app móvil es para cuentas de usuario normal. El administrador inicia
sesión en el panel web.

## Alternativa: ejecutar el panel con Vite en Windows

Si prefieres ejecutar el servidor web fuera de Docker, mantén PostgreSQL y la
API en ejecución y detén el servicio `web-admin` para liberar el puerto 5173:

```powershell
docker compose stop web-admin
Set-Location web-admin
npm install
npm run dev
```

Vite usa `http://localhost:8000` como destino de la API por defecto. Abre
<http://localhost:5173>. Para detener Expo o Vite, vuelve a su terminal y
presiona `Ctrl+C`.

## Detener los servicios

Para detener los contenedores sin borrar la base de datos:

```powershell
docker compose down
```

No uses `docker compose down -v` salvo que quieras eliminar también los datos
guardados de PostgreSQL.

## Solución rápida de problemas

- **El panel no conecta con la API en Docker:** confirma que `.env` contiene
  `VITE_API_URL=http://api:8000` y reinicia con
  `docker compose up -d --build api web-admin`.
- **La app del teléfono no conecta con la API:** verifica que ambos equipos
  estén en la misma Wi-Fi, que la IP de `mobile/.env` sea la actual y que
  <http://IP-DE-LA-COMPUTADORA:8000/health> abra desde el teléfono.
- **El puerto 5173 u 8081 ya está ocupado:** detén el servidor anterior con
  `Ctrl+C` en su terminal antes de iniciar otro.
- **Expo muestra un error de bundle:** detén Expo con `Ctrl+C` y reinícialo con
  `npx expo start --lan --clear`.
