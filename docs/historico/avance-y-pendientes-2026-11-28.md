# Avance y pendientes de Dump-IoT

> **Documento histórico:** este informe conserva un corte anterior y sus
> resúmenes y pendientes no reflejan todos los cambios recientes. Para el
> estado actual, la ejecución local y las pruebas funcionales, consulta el
> [contexto técnico del proyecto](../arquitectura/contexto-del-proyecto.md).

**Fecha:** 3 de diciembre de 2026
**Propósito:** dejar constancia del trabajo de backend realizado y organizar
los pendientes de integración, frontend y uso exclusivo de las máquinas.

## Resumen

El backend ya tiene implementados los principales endpoints de usuario,
categorías, puntos, historiales, premios y canjes. La revisión de Alembic
`20261128_0002` se aplicó en la instancia local de PostgreSQL levantada con
Docker y `alembic check` no detectó diferencias con los modelos.

El trabajo todavía no está completo de extremo a extremo: el proveedor de
visión real no está conectado, una inferencia aún no se convierte en una
decisión validada de aceptación que otorgue puntos, y el flujo de aceptación todavía no acredita puntos a partir de una inferencia.
La sesión QR exclusiva ya tiene una implementación inicial de backend y
frontend, pero todavía no se vincula con las clasificaciones, el firmware ni
las transacciones.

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
  clasificaciones e idempotencia. En esta actualización, las pruebas focalizadas
  de sesiones QR, correcciones y metadatos aprobaron **9 casos**. La suite
  completa obtuvo 63 aprobados y 4 fallidos al no poder autenticar contra el
  PostgreSQL local; las pruebas restantes que no requieren esa conexión
  aprobaron.
- La revisión `20261203_0004` añade sesiones QR de treinta minutos y correcciones
  administrativas auditadas; su aplicación debe verificarse en cada base
  objetivo.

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
  [fog-api-contract.md](../contratos/fog-api-contract.md).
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
  El QR fijo `dumpiot://machine/{machine_id}` reserva una sesión y permite
  finalizarla; la app recupera la sesión activa desde la API.
- **Panel administrativo (`web-admin/`):** permite consultar el historial de
  máquina, corregir la clase con motivo y auditoría, comparar la decisión
  original con la efectiva, y liberar sesiones abandonadas.
- Falta validar el funcionamiento de las aplicaciones en dispositivos y
  navegadores reales y aplicar la migración en el entorno objetivo.

## Estado del flujo de sesión QR y corrección

### Implementado

- El QR fijo identifica la máquina; la app solicita una sesión autenticada al
  escanearlo o al abrir el deep link.
- Cada usuario y máquina pueden tener como máximo una sesión activa. La
  migración aplica índices únicos parciales para reforzar la exclusividad.
- La sesión expira treinta minutos después de iniciarse, puede cerrarla su
  titular y puede liberar una sesión abandonada un administrador dejando un
  motivo.
- El panel permite corregir una clase no transaccionada con motivo obligatorio.
  Conserva la predicción/decisión originales y guarda por separado clase,
  decisión recalculada, administrador, fecha y motivo.
- La corrección usa la política de aceptación vigente y las lecturas físicas
  registradas; no vuelve a ejecutar el modelo porque no se almacenan las fotos.

### Fuera del alcance implementado

- Las clasificaciones todavía no reciben ni validan `machine_session_id`; el
  firmware no transmite la sesión QR.
- La sesión QR no se asocia a una clasificación, transacción ni acreditación
  de puntos. El firmware debe seguir enviando `anonymous_session_id: null`.
- Por tanto, reservar una máquina en la app no autoriza por sí solo al firmware
  ni garantiza que la máquina impida físicamente su uso por otra persona.

### Siguientes validaciones e integración

- Si dos usuarios intentan reservar la misma máquina al mismo tiempo, solo uno
  obtiene la sesión activa.
- Validar en un dispositivo el escaneo, deep link, recuperación tras reinicio,
  cierre manual, expiración, máquina ocupada y liberación desde el panel.
- Definir un contrato para que firmware consulte/verifique la sesión válida
  antes de procesar un objeto; no incluir credenciales de máquina en el QR.
- Diseñar después la asociación atómica entre sesión, clasificación aceptada,
  transacción e idempotencia de puntos. No confiar en un `id_usuario` enviado
  por el móvil o firmware.

## Lista priorizada de pendientes

1. **Cerrar el flujo válido de aceptación y puntos:** enlazar decisión Fog,
   comprobaciones físicas, sesión activa y transacción; asegurar atomicidad e
   idempotencia.
2. **Integrar la sesión QR con el firmware:** validar la reserva antes de
   procesar objetos y definir la asociación segura con clasificaciones.
3. **Integrar el proveedor Fog real:** conectar los pesos disponibles y probar
   la inferencia en el dispositivo Fog sin guardar imágenes en la base.
4. **Validar los frontends del QR:** probar escaneo, expiración, conflictos y
   cierre/liberación en dispositivos y navegadores reales.
5. **Integrar y probar el sistema completo:** API, PostgreSQL, aplicaciones,
   firmware/ESP32 y máquina física; comprobar desconexiones, errores y
   concurrencia.
6. **Validar entornos de entrega:** ejecutar migraciones y pruebas en la base
   objetivo, configurar secretos fuera del repositorio y revisar permisos de
   producción.

## Referencias

- [Guía de alcance de Persona A](backend-persona-a.md)
- [Contrato inicial de entrada Fog](../contratos/fog-api-contract.md)
