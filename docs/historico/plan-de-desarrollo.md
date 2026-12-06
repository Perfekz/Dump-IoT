# Dump-IoT

## 1. Descripción general y nomenclatura del proyecto

**Dump-IoT** es una solución integral basada en el Internet de las Cosas (IoT) diseñada para optimizar la recolección, clasificación y valorización de residuos reciclables en entornos urbanos y comunitarios. El nombre del proyecto nace de la combinación de la expresión en inglés *"Dump it"* (deséchalo) y el acrónimo **IoT** (*Internet of Things*).

Dentro de este ecosistema, la máquina expendedora inversa (RVM, *Reverse Vending Machine*) recibe el nombre comercial de **Dumpy+**. Esta cabina inteligente es el punto físico de interacción que recibe los recipientes, valida su material combinando visión artificial y sensores físicos, y procesa la separación automática de los materiales aceptados.

Las categorías previstas para el sistema de visión artificial son:

* `BOTELLA_PLASTICA`: botella plástica, preferiblemente PET.

* `LATA`: lata metálica.

* `CARTON`: recipiente de cartón para bebidas; se rechaza.

* `VIDRIO`: botella de vidrio; se rechaza.

* `INVALIDO` / `OTRO`: categoría adicional por evaluar cuando exista un conjunto de datos suficiente.

La aceptación de un objeto no dependerá exclusivamente de la cámara. El sistema combinará la predicción visual con la lectura del sensor inductivo y la medición del peso. El prototipo podrá funcionar con una sesión de usuario activa o sin ella, registrando los materiales de forma asociada a la sesión o como reciclaje anónimo, respectivamente.

> **Nota de viabilidad:** antes de comprometer el diseño final, se debe probar la compatibilidad real de la cámara OV3660 con la placa y el firmware elegidos, así como la posibilidad de ejecutar el modelo de visión artificial en el ESP32-S3. El entrenamiento en una computadora y la inferencia en el microcontrolador son etapas diferentes.

## 2. Stack tecnológico

### 2.1. Firmware y control del hardware

**Tecnología principal: MicroPython**

Se utilizará MicroPython para programar el ESP32-S3 y controlar, cuando exista soporte compatible, los sensores, los servomotores, la conexión Wi-Fi y la lógica de funcionamiento de la máquina.

Responsabilidades previstas:

* Lectura de la celda de carga mediante el módulo HX711.

* Lectura del sensor inductivo mediante una interfaz eléctrica segura.

* Control de los dos servomotores.

* Coordinación del proceso de recepción, validación y separación.

* Comunicación con el backend mediante HTTP/REST.

* Gestión de errores y, si resulta viable, almacenamiento temporal de eventos durante una desconexión.

**Advertencia sobre la cámara:** la OV3660 puede requerir un firmware, controlador o integración nativa específica. No se debe asumir que podrá capturarse y procesarse desde MicroPython sin una prueba previa. Si la integración de cámara o la inferencia no es viable, se evaluará un componente nativo basado en ESP-IDF/C++ o el procesamiento de imágenes en un dispositivo externo.

### 2.2. Backend y API

**Tecnología principal: Python + FastAPI**

FastAPI expondrá los endpoints que utilizarán la máquina y las aplicaciones cliente.

Responsabilidades previstas:

* Registro e inicio de sesión de usuarios.

* Gestión de sesiones de reciclaje.

* Asociación de eventos a un usuario o al modo anónimo.

* Registro de clasificación, peso, fecha, máquina y resultado.

* Cálculo de créditos según las reglas definidas.

* Consulta de historial y estadísticas.

* Funciones administrativas.

* Validación de solicitudes y control de acceso.

Tecnologías complementarias sugeridas:

* **SQLAlchemy:** acceso a la base de datos desde Python.

* **Alembic:** control de migraciones del esquema.

* **JWT:** autenticación mediante tokens, si el equipo implementa su propio sistema de autenticación.

* **HTTP/REST:** comunicación inicial entre ESP32, backend y aplicaciones.

* **WebSockets o actualización periódica:** actualización del progreso durante una sesión. Se elegirá el mecanismo según la complejidad y las limitaciones reales del prototipo.

### 2.3. Aplicación móvil

**Tecnología principal: React Native + JavaScript + Expo**

Se propone React Native porque el equipo tiene experiencia previa con Expo y puede trabajar sin incorporar TypeScript desde el inicio.

Funciones previstas:

* Escaneo del QR asociado a la máquina.

* Inicio y finalización de sesiones.

* Visualización del estado de la sesión.

* Actualización de los objetos aceptados y los créditos obtenidos.

* Consulta del historial del usuario.

El QR identificará la máquina; no deberá contener contraseñas ni conceder privilegios administrativos por sí mismo.

### 2.4. Panel administrativo

**Alternativa propuesta: React + JavaScript**

El panel administrativo podrá desarrollarse como una aplicación web separada, consumiendo la misma API de FastAPI.

Funciones previstas:

* Consulta de cantidades de latas y botellas procesadas.

* Consulta de registros anónimos.

* Estadísticas por periodo.

* Consulta de actividad y eventos de las máquinas.

* Visualización de errores o eventos pendientes, si se implementa esa funcionalidad.

Para reducir el alcance, el equipo puede comenzar con un panel web mínimo o posponerlo hasta que el flujo de reciclaje principal funcione.

### 2.5. Base de datos

**Recomendación: PostgreSQL**

PostgreSQL se propone como base de datos relacional para mantener relaciones consistentes entre usuarios, sesiones anónimas, historial de reciclaje, detalle de transacciones y categorías de materiales.

#### Modelo de Entidad-Relación

![Diagrama entidad-relación de la base de datos](../arquitectura/diagrama-er.svg)

El archivo editable del diagrama está disponible en [Dump-IoT - ER Diagram.drawio](../arquitectura/diagrama-er.drawio).

#### Descripción del modelo de datos

* **`usuarios`**: Almacena los usuarios registrados en el sistema, diferenciando entre roles (`admin` o `registrado`) y llevando el saldo de puntos acumulados y canjeados.

* **`sesiones_anonimas`**: Registra las sesiones iniciadas sin autenticación de usuario para permitir el uso anónimo de la máquina.

* **`categorias_material`**: Define los tipos de material aceptados (`lata`, `botella`), sus límites de peso válidos (`peso_minimo`, `peso_maximo`) y los puntos que otorgan.

* **`historial_reciclaje`**: Actúa como cabecera de la transacción de reciclaje. Se asocia de manera excluyente a un `id_usuario` (si es registrado) o a un `id_sesion_anonima` (si es anónimo), acumulando los puntos totales de la sesión.

* **`detalle_transaccion`**: Almacena el desglose por tipo de material dentro de cada transacción, incluyendo la cantidad, peso promedio detectado y los puntos generados por categoría.

### 2.6. Visión artificial y entrenamiento

**Herramientas principales: Python + Ultralytics YOLO**

El entrenamiento se realizará en una computadora local utilizando *transfer learning* a partir de modelos preentrenados, ajustándolos con el dataset del proyecto.

Herramientas y tareas:

- **Python:** preparación de datos, scripts de entrenamiento y evaluación.
- **Ultralytics YOLO:** ajuste de modelos preentrenados (`YOLO11s` o `YOLOv8s`) para la detección de objetos.
- **OpenCV:** inspección, conversión y análisis auxiliar de imágenes cuando sea necesario.
- **Dataset TACO + fotografías propias:** datos para entrenamiento, validación y prueba.
- **Métricas:** precisión, recall, mAP cuando corresponda, matriz de confusión, tiempo de inferencia y tamaño del modelo.

Clases iniciales:

| Clase del dataset | Resultado esperado en el RVM |
|---|---|
| `BOTELLA_PLASTICA` | Candidata a aceptación, sujeta a las demás validaciones. |
| `LATA` | Candidata a aceptación, sujeta a las demás validaciones. |
| `CARTON` | Rechazar. |
| `VIDRIO` | Rechazar. |

Una clase `OTRO` o `INVALIDO` podría ser útil, pero requiere ejemplos diversos y suficientes. Un modelo entrenado solo con cuatro clases no puede garantizar que identifique correctamente cualquier objeto desconocido.

#### Flujo de entrenamiento

1. Revisar las imágenes y las anotaciones de TACO.
2. Añadir fotografías propias tomadas con distintos objetos, ángulos, orientaciones y condiciones de iluminación.
3. Revisar las cajas delimitadoras y las etiquetas.
4. Separar los datos en entrenamiento, validación y prueba, evitando que imágenes duplicadas o casi idénticas queden repartidas entre los conjuntos.
5. Ajustar una variante liviana preentrenada (`YOLO11s` o `YOLOv8s`).
6. Evaluarlo con fotografías no utilizadas durante el entrenamiento, especialmente imágenes capturadas dentro de la cabina real.
7. Registrar métricas y analizar los errores por clase.

#### Consideración de despliegue (Inferencia Externa / Fog Computing)

Para optimizar el tiempo de desarrollo y garantizar la mayor precisión sin sobrecargar el microcontrolador ESP32-S3, el sistema utilizará un esquema de **inferencia externa con arquitectura Fog**:

- **Arquitectura Fog:** La inferencia no se ejecutará en la placa ESP32-S3. La captura de la cámara OV3660 se enviará mediante una petición HTTP POST desde el ESP32-S3 hacia la API del backend (FastAPI) alojada localmente en una laptop o servidor Fog de la red local.
- **Selección del modelo:** Se utilizará la

### 2.7. Herramientas generales

* **Git y GitHub:** control de versiones y colaboración.

* **VS Code:** edición de código.

* **Postman o Swagger/OpenAPI:** pruebas de la API.

* **Jupyter Notebook o scripts Python:** exploración y evaluación del dataset, según preferencia.

* **Gestor de tareas compartido:** seguimiento de issues, tareas, responsables y bloqueos.

## 3. Lista actual de componentes de hardware

La lista siguiente refleja el diseño considerado hasta ahora. Los modelos concretos y las cantidades deben verificarse con las fichas técnicas de los productos que finalmente se compren.

| Componente | Cantidad | Función | 
| ----- | ----- | ----- | 
| ESP32-S3-CAM con ESP32-S3-N16R8 y cámara OV3660 | 1 | Control principal y captura de imágenes. Confirmar que la variante comprada incluye la cámara OV3660. | 
| Sensor inductivo LJ12A3-4-Z/BX | 1 | Detectar la presencia de material metálico, como una lata. | 
| Celda de carga de 10 kg | 1 | Medir el peso del objeto. | 
| Módulo HX711 | 1 | Amplificar y convertir la señal de la celda de carga para leerla desde el ESP32. | 
| Servomotor MG996R | 2 | Primer mecanismo: separar aceptados e inválidos. Segundo mecanismo: separar latas y botellas plásticas. | 
| Fuente de alimentación de 12 V, aproximadamente 5 A | 1 | Fuente principal propuesta; confirmar el consumo total de los servos y demás componentes. | 
| Convertidor reductor DC-DC de 12 V a 5 V | 1 | Obtener una tensión adecuada para los componentes que requieran 5 V. | 
| Adaptador de nivel o interfaz de señal | Según necesidad | Proteger los GPIO de 3,3 V del ESP32 si el sensor inductivo entrega una tensión superior. | 
| Cables, conectores y terminales | Según necesidad | Interconexión del sistema. | 
| Protoboard o PCB | 1 | Montaje de la electrónica; para la versión final se prefiere una conexión firme y segura. | 
| Ejes, acoples, soportes y elementos mecánicos | Según diseño | Transmitir el movimiento de los servos a las compuertas o mecanismos de separación. | 
| Material de impresión 3D | Según diseño | Fabricación de la cabina, soportes y mecanismos. | 
| MDF, acrílico u otro material estructural | Según diseño | Construcción del cuerpo de la máquina. | 
| Contenedor para objetos inválidos | 1 | Acumular recipientes rechazados. | 
| Contenedor para latas | 1 | Almacenar latas aceptadas. | 
| Contenedor para botellas plásticas | 1 | Almacenar botellas plásticas aceptadas. | 
| Tornillos, tuercas y otros elementos de fijación | Según diseño | Ensamblaje de la estructura. | 

### Precauciones de hardware

* El sensor inductivo LJ12A3-4-Z/BX suele trabajar con una alimentación superior a 3,3 V. Hay que verificar el cableado y la tensión real de su salida; no se debe conectar directamente una señal de 5 V o 12 V a un GPIO del ESP32-S3.

* Los servos pueden demandar picos de corriente importantes. Se debe comprobar que la fuente y el convertidor soportent el consumo previsto y conectar las tierras de manera apropiada.

* La asignación de GPIO debe hacerse usando el pinout exacto de la placa, reservando los pines utilizados por la cámara y evitando pines incompatibles con el arranque u otros periféricos.

* La celda de carga debe montarse mecánicamente para que el peso del objeto se transmita correctamente y no reciba fuerzas laterales excesivas.

* La cámara debe tener una iluminación relativamente controlada y una posición estable para reducir errores de clasificación.

* Debe verificarse la compatibilidad de la OV3660 con la placa, el firmware y el método de inferencia seleccionado antes de cerrar el diseño.

## 4. Plan de desarrollo para cinco integrantes

### 4.1. Distribución de responsabilidades

| Integrante | Área principal | Responsabilidades | 
| ----- | ----- | ----- | 
| Integrante 1 | Software: backend | API FastAPI, autenticación, usuarios, sesiones, lógica de créditos, endpoints y validaciones. | 
| Integrante 2 | Software: aplicación | React Native + JavaScript + Expo, escaneo QR, interfaz de sesión, historial y conexión con la API. Puede asumir el panel administrativo web si el alcance lo permite. | 
| Integrante 3 | Hardware y firmware | ESP32-S3, MicroPython, integración de sensores, HX711, lectura del sensor inductivo y control de servos. Colabora en las pruebas de la cámara. | 
| Integrante 4 | Hardware y simulación | Diseño mecánico y CAD, simulación del flujo de separación, cabina, compuertas, contenedores, alimentación y montaje físico. Colabora con el integrante 3 en la integración. | 
| Integrante 5 | Visión artificial | Curación del dataset, anotaciones, entrenamiento YOLO, evaluación, análisis de errores y pruebas de despliegue. | 

Aunque cada integrante tenga un área principal, las interfaces entre módulos deben acordarse en conjunto. El integrante 5 debe trabajar con los integrantes 3 y 4 para probar la cámara en condiciones reales de la cabina.

### 4.2. Fases sugeridas

El calendario puede adaptarse a la fecha de entrega. Como referencia, se propone un plan de **ocho semanas**. Algunas actividades deben realizarse en paralelo.

| Semana | Software (integrantes 1 y 2) | Hardware y simulación (integrantes 3 y 4) | Visión artificial (integrante 5) | Entregable | 
| ----- | ----- | ----- | ----- | ----- | 
| 1\. Diseño | Definir entidades, endpoints, flujo de sesión y pantallas. | Confirmar componentes, pinout, alimentación y diseño mecánico inicial. | Auditar TACO, revisar anotaciones y definir clases. | Arquitectura y requisitos acordados. | 
| 2\. Pruebas técnicas | Crear proyecto FastAPI, estructura de la base de datos y prototipo de navegación. | Probar placa, HX711, sensor inductivo y servos por separado. Verificar cámara OV3660. | Preparar los conjuntos de entrenamiento, validación y prueba; organizar fotografías propias. | Pruebas de viabilidad documentadas. | 
| 3\. Módulos básicos | Implementar usuarios, máquinas, eventos y sesiones. | Integrar sensores y probar el movimiento de los servos de forma controlada. | Entrenar una primera línea base con un modelo preentrenado. | Primera versión de cada módulo. | 
| 4\. Integración inicial | Completar endpoints y conectar la aplicación con FastAPI. | Construir o imprimir la cabina y simular el recorrido de objetos. | Evaluar la línea base y detectar errores de clasificación. | Primera integración de software y hardware. | 
| 5\. Clasificación y registro | Implementar registro de objetos aceptados, inválidos y anónimos. | Integrar lectura de peso, sensor inductivo y resultado visual en la lógica de decisión. | Añadir datos propios, ajustar el modelo y comparar resultados. | Flujo de clasificación completo en pruebas. | 
| 6\. Sesiones y separación | Implementar inicio y fin de sesión, créditos e historial. | Integrar ambos mecanismos de separación y probar con recipientes reales. | Probar imágenes tomadas dentro de la cabina y estudiar la inferencia local o externa. | Prototipo funcional integrado. | 
| 7\. Pruebas y correcciones | Probar errores de API, sesiones simultáneas y actualizaciones de estado. | Medir errores de peso, atascos, movimientos y recuperación tras reinicios. | Analizar matriz de confusión, falsos aceptados y falsos rechazos. | Informe de pruebas y correcciones. | 
| 8\. Validación y presentación | Corregir interfaz, documentación y demostración. | Ajustar estructura, seguridad eléctrica y presentación física. | Congelar versión del modelo, registrar métricas y documentar limitaciones. | Prototipo final y documentación. | 

### 4.3. Hitos que deben aprobarse antes de avanzar

**Hito 1 — Viabilidad de la placa y la cámara**

Confirmar que la OV3660 puede capturar imágenes con la placa seleccionada y que existe una ruta viable para ejecutar el clasificador. Si no se logra, decidir pronto entre un componente nativo o inferencia externa.

**Hito 2 — Sensores y mecanismos aislados**

Validar que el HX711 produce lecturas estables, que el sensor inductivo detecta latas en la posición prevista y que los servos pueden mover los mecanismos sin sobrecarga.

**Hito 3 — Contrato de la API**

Definir un formato común para cada evento: identificador único, máquina, clasificación, peso, resultado, fecha y sesión opcional. Esto permite que hardware y software trabajen en paralelo.

**Hito 4 — Clasificador evaluado**

No basta con mostrar ejemplos acertados. El integrante de visión debe documentar el rendimiento en imágenes independientes y probar los errores que pueden provocar una aceptación incorrecta.

**Hito 5 — Flujo completo**

Demostrar el recorrido de un objeto desde la introducción en la cabina hasta la clasificación, separación y registro, tanto con sesión de usuario como en modo anónimo.

### 4.4. Coordinación del equipo

* Utilizar un repositorio Git compartido y ramas por módulo.

* Registrar las tareas y los bloqueos en GitHub Issues o en un tablero compartido.

* Definir desde la primera semana los contratos de la API y el formato de los eventos.

* Realizar una reunión semanal breve para revisar avances, pruebas y dependencias.

* Guardar fotografías de las pruebas, resultados del modelo, versiones de firmware y cambios mecánicos.

* Reservar tiempo para integración física: los componentes pueden funcionar por separado y fallar al conectarse en conjunto.

## 5. Criterios de éxito del prototipo

El proyecto se considerará listo para la demostración cuando pueda:

1. Capturar imágenes de forma estable en la cabina.

2. Leer el peso y el sensor inductivo sin comprometer los GPIO.

3. Combinar la información visual y las lecturas físicas para decidir si un objeto es aceptado.

4. Dirigir latas y botellas plásticas a sus respectivos contenedores, y los objetos rechazados al contenedor de inválidos.

5. Registrar los eventos con una sesión de usuario o como reciclaje anónimo.

6. Mostrar en la aplicación el progreso de una sesión y sus créditos.

7. Presentar métricas del modelo y documentar sus limitaciones.

8. Gestionar de forma segura fallos de conexión, errores de clasificación y problemas mecánicos previsibles.