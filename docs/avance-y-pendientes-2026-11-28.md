# Avance y pendientes de Dump-IoT

**Fecha:** 28 de noviembre de 2026  
**Propósito:** dejar constancia del trabajo de backend realizado y organizar
los pendientes de integración, frontend y uso exclusivo de las máquinas.

## Resumen

El backend ya tiene implementados los principales endpoints de usuario,
categorías, puntos, historiales, premios y canjes. La revisión de Alembic
`20261128_0002` se aplicó en la instancia local de PostgreSQL levantada con
Docker y `alembic check` no detectó diferencias con los modelos.

El trabajo todavía no está completo de extremo a extremo: el proveedor de
visión real no está conectado, una inferencia aún no se convierte en una
decisión validada de aceptación que otorgue puntos, y los frontends no tienen
los flujos de producto implementados. Tampoco existe todavía la sesión QR
exclusiva por máquina descrita en este documento.

## Trabajo realizado

### Backend

- Se implementaron autenticación JWT, registro público de clientes,
  autorización por rol, perfil propio y consulta administrativa de usuarios.
- Se implementó la gestión de categorías y los puntos configurables por
  categoría.
- Se implementó el registro de transacciones y el cálculo de puntos por
  detalle y total. El saldo del usuario se actualiza junto con la transacción.
- Se añadieron historiales de reciclaje propios y administrativos con filtros.
- Se añadieron catálogo y gestión administrativa de premios, canjes
  inmediatos e historiales de canje. El descuento de puntos es atómico.
- Se añadieron el historial administrativo de inferencias y el guardado
  idempotente de resultados exitosos por UUID y hash de petición. No se guardan
  las imágenes en PostgreSQL.
- Se requiere autenticación de máquina para las rutas de máquina, salvo que se
  habilite explícitamente el modo abierto de desarrollo.
- Se agregaron pruebas para endpoints, autorización, puntos, canjes,
  clasificaciones e idempotencia. La última validación registrada de la suite
  del API fue de **40 pruebas aprobadas**.

### Migración y base de datos

- Se aplicó `20261128_0002_rewards_and_machine_events` en la base local de
  Docker.
- La instancia no tenía una revisión registrada: Alembic aplicó también la
  revisión inicial `20261121_0001` y después la revisión `20261128_0002`.
- `alembic current` reportó `20261128_0002 (head)`.
- `alembic check` terminó con `No new upgrade operations detected`.

Esto confirma la instancia local utilizada; no certifica que la migración se
haya aplicado en otros entornos o bases de datos.

## Estado actual de Fog y aceptación

- El contrato de entrada Fog está documentado en
  [fog-api-contract.md](fog-api-contract.md).
- El proveedor de visión real sigue sin configurarse. La ruta devuelve
  `503 VISION_UNAVAILABLE` hasta que estén disponibles los pesos y el
  adaptador del modelo.
- La ruta de clasificación guarda inferencias completadas, pero una predicción
  no representa por sí sola una aceptación.
- **Pendiente crítico:** conectar la decisión Fog y las comprobaciones físicas
  acordadas con el servicio de transacciones. El endpoint de transacciones
  todavía no demuestra que la petición corresponda a un objeto aceptado por el
  backend. No debe conectarse al flujo de usuario como si esa validación ya
  existiera ni confiar en un `id_usuario` enviado por el cliente.
- También falta vincular la inferencia, la transacción y la identidad/sesión
  activa de la persona, de forma que reintentos no otorguen puntos duplicados.

Los umbrales de visión y las reglas físicas deben definirse con el equipo y con
pruebas; no se deben inventar valores de confianza o peso.

## Estado del frontend

Los flujos del frontend se implementan por etapas:

- **Móvil (`mobile/`):** permite iniciar sesión y registrarse como usuario
  normal, consultar perfil, puntos, historiales, premios y realizar canjes.
  Incluye lectura de QR, pero no inicia sesiones de máquina ni acredita puntos:
  esas operaciones aún no están disponibles en la API.
- **Panel administrativo (`web-admin/`):** la aplicación actual solo muestra
  el título del panel. Faltan inicio de sesión y pantallas para usuarios,
  categorías/puntos, premios y los historiales administrativos.
- Falta validar el funcionamiento de las aplicaciones en dispositivos y
  navegadores reales. El flujo de sesión exclusiva de máquina sigue pendiente
  del backend.

## Pendiente: sesión exclusiva de máquina iniciada por QR

### Comportamiento requerido

Cada máquina tendrá un QR fijo colocado físicamente en ella. El QR identifica
la máquina; escanearlo inicia una solicitud de sesión para esa máquina.
Mientras exista una sesión activa de una persona, ninguna otra persona debe
poder iniciar una sesión o utilizar esa máquina. La aplicación debe informar
que está ocupada y no permitir que el segundo usuario continúe.

El QR fijo identifica la máquina, pero no debe ser la única autorización: la
sesión debe quedar asociada en el backend al usuario autenticado y a la máquina.
La máquina debe aceptar operaciones únicamente para la sesión activa válida.

### Trabajo de implementación

1. Definir el modelo de sesión activa y su ciclo de vida, incluyendo la
   asociación entre usuario, máquina y transacciones.
2. Añadir una operación atómica para reservar/iniciar sesión solo si la máquina
   no tiene otra activa. Dos solicitudes simultáneas deben producir como máximo
   una reserva exitosa.
3. Definir cómo consulta la aplicación si la máquina está libre, ocupada por
   esa persona u ocupada por otra.
4. Añadir el cierre explícito al terminar el uso y un mecanismo de vencimiento
   o recuperación para sesiones abandonadas, desconexiones o cierres
   inesperados. El plazo y las reglas de recuperación están por acordar.
5. Asociar la sesión activa con clasificaciones y transacciones; no aceptar
   que el móvil elija directamente el usuario al que se acreditan puntos.
6. Diseñar la experiencia móvil para escanear el QR y mostrar los estados
   “disponible”, “en uso por ti”, “ocupada por otra persona” y “sesión
   finalizada”.
7. Probar concurrencia, expiración, reintentos y seguridad del flujo.

### Criterios de aceptación para el QR

- Si dos usuarios intentan reservar la misma máquina al mismo tiempo, solo uno
  obtiene la sesión activa.
- Mientras está ocupada, otro usuario recibe un resultado de “máquina ocupada”
  y no puede enviar objetos ni recibir puntos en esa máquina.
- Solo el titular de la sesión activa puede continuar el flujo asociado.
- Al finalizar o expirar la sesión, la máquina puede reservarse de nuevo.
- Un reintento de la misma solicitud no crea sesiones ni transacciones
  duplicadas ni acredita puntos dos veces.
- La reserva y liberación sobreviven reinicios del cliente; su estado se
  determina desde el backend.

## Lista priorizada de pendientes

1. **Cerrar el flujo válido de aceptación y puntos:** enlazar decisión Fog,
   comprobaciones físicas, sesión activa y transacción; asegurar atomicidad e
   idempotencia.
2. **Implementar sesión exclusiva por QR:** modelo persistente, reserva
   atómica, estado, cierre y recuperación de sesiones abandonadas.
3. **Integrar el proveedor Fog real:** conectar los pesos disponibles y probar
   la inferencia en el dispositivo Fog sin guardar imágenes en la base.
4. **Completar el frontend móvil:** integrar el escaneo QR con el futuro estado
   de máquina y el flujo de aceptación; la cuenta, puntos, historiales,
   catálogo y canjes ya están conectados a los endpoints disponibles.
5. **Construir el panel administrativo web:** acceso de administrador,
   usuarios, categorías y puntos, premios, historial de reciclaje, canjes e
   historial de máquina.
6. **Integrar y probar el sistema completo:** API, PostgreSQL, aplicaciones,
   firmware/ESP32 y máquina física; comprobar desconexiones, errores y
   concurrencia.
7. **Validar entornos de entrega:** ejecutar migraciones y pruebas en la base
   objetivo, configurar secretos fuera del repositorio y revisar permisos de
   producción.

## Referencias

- [Guía de alcance de Persona A](backend-persona-a.md)
- [Contrato inicial de entrada Fog](fog-api-contract.md)
