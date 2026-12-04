import network
import socket
import ssl
import ujson
import utime
import urandom
import gc
import jpeg
import machine
from camera import Camera, FrameSize, PixelFormat, GrabMode
from machine import Pin, PWM
from firmware_config import (
    WIFI_SSID,
    WIFI_PASSWORD,
    FOG_BASE_URL,
    MACHINE_ID,
    MACHINE_API_KEY,
)
 
# ==============================================================================
# 1. CONFIGURACIÓN DE RED Y API (Ajustar antes de subir a la placa)
# ==============================================================================
# Modo de operación:
# True  -> Flujo QR completo (session-state, chamber-state, /classifications/pending + revisión en app)
# False -> Flujo clásico inmediato (/classifications sin sesión QR)
USE_QR_SESSION = True

# Confirmación de cabina vacía:
# True  -> balanza + foto analizada por la API (POST chamber-image). Requerido
#          con la configuración por defecto de la API.
# False -> solo balanza (POST chamber-state EMPTY). Solo para pruebas sin
#          cámara calibrada; la API debe tener CHAMBER_EMPTY_REQUIRES_CAMERA=false.
USAR_CAMARA_PARA_VACIO = True
 
# ==============================================================================
# 2. PINES DEL HARDWARE (Según esquema Dumpy+ conexiones.html)
# ==============================================================================
PIN_HX711_DT = 14
PIN_HX711_SCK = 21
PIN_INDUCTIVO = 1      # Con diodo 1N5817 (franja hacia el cable negro del sensor)
PIN_SERVO_1 = 42       # Servo 1: aceptado / inválido
PIN_SERVO_2 = 41       # Servo 2: lata / botella
 
# ==============================================================================
# 3. CALIBRACIÓN DE SENSORES Y ACTUADORES
# ==============================================================================
# Factor obtenido con calibrar_hx711.py
FACTOR_HX711 = 55.47
 
# Umbrales físicos locales para detectar presencia en la cámara
PESO_DETECTAR_G = 5.0      # Mínimo para considerar que hay un objeto en la cabina
TOLERANCIA_ESTABLE_G = 2.0 # Variación máxima para considerar el peso estabilizado
 
# Servos de rotación continua (segundos de giro desde reposo y pulso PWM en us)
SERVO_NEUTRO_US = 1500
S1_T = {"reposo": 0.0, "aceptado": 0.5, "invalido": -0.5}
VEL_US_S1 = 200
 
S2_T = {"reposo": 0.0, "lata": 0.4, "botella": -0.4}
VEL_US_S2 = 200
 
# Tiempos de contrato API (segundos)
INTERVALO_HEARTBEAT_S = 5   # Reporte periódico de EMPTY/OCCUPIED (validez 15 s en backend)
POLL_SESSION_S = 3          # Consulta periódica; además se revalida antes de iniciar cada ciclo
POLL_PENDING_S = 2          # Espera entre consultas mientras usuario confirma en app
TIMEOUT_PENDING_S = 600     # 10 minutos máximo de espera de revisión humana
TIMEOUT_CABINA_VACIA_S = 120
INTERVALO_VERIFICACION_CAMARA_S = 2  # Reintento de foto si la cámara aún ve algo
MAX_REINTENTOS_HTTP = 3
 
# ==============================================================================
# 4. DRIVER HX711
# ==============================================================================
class HX711:
    def __init__(self, dt_pin, sck_pin, factor=200.0):
        self.dt = Pin(dt_pin, Pin.IN)
        self.sck = Pin(sck_pin, Pin.OUT)
        self.sck.value(0)
        self.factor = factor
        self.offset = 0
 
    def _read_raw(self):
        t0 = utime.ticks_ms()
        while self.dt.value() == 1:
            if utime.ticks_diff(utime.ticks_ms(), t0) > 1000:
                raise RuntimeError("Timeout leyendo HX711")
            utime.sleep_us(10)
 
        count = 0
        for _ in range(24):
            self.sck.value(1)
            utime.sleep_us(1)
            count = (count << 1) | self.dt.value()
            self.sck.value(0)
            utime.sleep_us(1)
 
        # Pulso 25 -> Canal A, ganancia 128
        self.sck.value(1)
        utime.sleep_us(1)
        self.sck.value(0)
        utime.sleep_us(1)
 
        if count & 0x800000:
            count |= ~0xFFFFFF
        return count
 
    def tarar(self, muestras=15):
        total = 0
        validas = 0
        for _ in range(muestras):
            try:
                total += self._read_raw()
                validas += 1
            except Exception:
                pass
            utime.sleep_ms(30)
        if validas == 0:
            raise RuntimeError("No se pudo tarar el HX711")
        self.offset = total // validas
 
    def leer_gramos(self, muestras=7):
        lecturas = []
        for _ in range(muestras):
            try:
                raw = self._read_raw()
                g = (raw - self.offset) / self.factor
                lecturas.append(g)
            except Exception:
                pass
            utime.sleep_ms(25)
        if not lecturas:
            raise RuntimeError("Fallo de lectura en celda de carga")
        lecturas.sort()
        mediana = lecturas[len(lecturas) // 2]
        return round(max(0.0, mediana), 3)
 
# ==============================================================================
# 5. CONTROL DE SERVOS (UNO A LA VEZ PARA EVITAR CAÍDAS DE TENSIÓN)
# ==============================================================================
servo1_pwm = PWM(Pin(PIN_SERVO_1), freq=50)
servo2_pwm = PWM(Pin(PIN_SERVO_2), freq=50)
 
def _set_servo_us(pwm_obj, us):
    duty_ns = int(us * 1000)
    pwm_obj.duty_ns(duty_ns)
 
def detener_servos():
    _set_servo_us(servo1_pwm, SERVO_NEUTRO_US)
    _set_servo_us(servo2_pwm, SERVO_NEUTRO_US)
 
def mover_servo_continuo(pwm_obj, tiempo_s, vel_us):
    detener_servos()
    if abs(tiempo_s) < 0.01:
        return
    direccion = 1 if tiempo_s > 0 else -1
    pulso = SERVO_NEUTRO_US + (direccion * vel_us)
    _set_servo_us(pwm_obj, pulso)
    utime.sleep_ms(int(abs(tiempo_s) * 1000))
    _set_servo_us(pwm_obj, SERVO_NEUTRO_US)
    utime.sleep_ms(150)
 
def ejecutar_accion_fisica(decision):
    """
    Mapea result.decision.status y result.decision.destination del contrato API
    a los actuadores físicos.
    """
    status = decision.get("status", "REJECTED")
    destination = decision.get("destination", "REJECT_BIN")
    print("[ACTUADOR] Status:", status, "| Destination:", destination)
 
    if status == "ACCEPTED" and destination == "LATA":
        # 1. Posicionar aleta hacia LATA (Servo 2)
        mover_servo_continuo(servo2_pwm, S2_T["lata"], VEL_US_S2)
        # 2. Tumbar objeto (Servo 1)
        mover_servo_continuo(servo1_pwm, S1_T["aceptado"], VEL_US_S1)
        # 3. Regresar aleta
        mover_servo_continuo(servo2_pwm, -S2_T["lata"], VEL_US_S2)
 
    elif status == "ACCEPTED" and destination == "BOTELLA_PLASTICA":
        # 1. Posicionar aleta hacia BOTELLA (Servo 2)
        mover_servo_continuo(servo2_pwm, S2_T["botella"], VEL_US_S2)
        # 2. Tumbar objeto (Servo 1)
        mover_servo_continuo(servo1_pwm, S1_T["aceptado"], VEL_US_S1)
        # 3. Regresar aleta
        mover_servo_continuo(servo2_pwm, -S2_T["botella"], VEL_US_S2)
 
    else:
        # REJECTED, INCONCLUSIVE o REJECT_BIN -> expulsar hacia rechazo
        mover_servo_continuo(servo1_pwm, S1_T["invalido"], VEL_US_S1)
 
    detener_servos()
 
# ==============================================================================
# 6. CÁMARA OV3660 (ESP32-S3-CAM)
# ==============================================================================
# El JPEG por hardware del OV3660 no funciona con este firmware: se captura en
# RGB565 y se codifica a JPEG por software.
CAM_TAMANO = FrameSize.VGA
CAM_ANCHO, CAM_ALTO = 640, 480
CAM_CALIDAD_JPEG = 85      # 0-100, mayor = mejor imagen pero más lento
 
cam = None
encoder = None
 
def iniciar_camara():
    global cam, encoder
    if cam is not None:
        try:
            cam.deinit()
        except Exception:
            pass
        cam = None
    # Pines estándar ESP32-S3-CAM (OV3660 / OV2640)
    cam = Camera(
        data_pins=[11, 9, 8, 10, 12, 18, 17, 16],  # d0..d7
        vsync_pin=6,
        href_pin=7,
        sda_pin=4,
        scl_pin=5,
        pclk_pin=13,
        xclk_pin=15,
        xclk_freq=10000000,  # 10 MHz: a 20 MHz llegaban cuadros VGA incompletos
        powerdown_pin=-1,
        reset_pin=-1,
        pixel_format=PixelFormat.RGB565,
        frame_size=CAM_TAMANO,
        fb_count=2,
        grab_mode=GrabMode.LATEST,
    )
    encoder = jpeg.Encoder(
        width=CAM_ANCHO, height=CAM_ALTO,
        pixel_format="RGB565_BE", quality=CAM_CALIDAD_JPEG,
    )
 
def capturar_jpeg():
    gc.collect()
    # Descartar 2 frames viejos del buffer antes de capturar el actual
    for _ in range(2):
        cam.capture()
        utime.sleep_ms(40)
    crudo = cam.capture()
    if not crudo or len(crudo) != CAM_ANCHO * CAM_ALTO * 2:
        raise RuntimeError("Captura RGB565 vacía o incompleta")
    # Copia propia para que la imagen no cambie durante los reintentos HTTP
    buf = bytes(encoder.encode(crudo))
    if len(buf) < 100:
        raise RuntimeError("Codificación JPEG inválida")
    return buf
 
# ==============================================================================
# 7. UTILIDADES: WIFI, NTP, UUID v4 Y CLIENTE HTTP/MULTIPART
# ==============================================================================
def conectar_wifi():
    wlan = network.WLAN(network.STA_IF)
    # Reinicia la interfaz para evitar "Wifi Internal State Error"
    wlan.active(False)
    utime.sleep_ms(500)
    wlan.active(True)
    utime.sleep_ms(1000)
    if not wlan.isconnected():
        print("[WIFI] Conectando a", WIFI_SSID, "...")
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        t0 = utime.ticks_ms()
        while not wlan.isconnected():
            if utime.ticks_diff(utime.ticks_ms(), t0) > 20000:
                raise RuntimeError("Timeout conectando a Wi-Fi")
            utime.sleep_ms(300)
    print("[WIFI] Conectado. IP:", wlan.ifconfig()[0])
 
def sincronizar_hora():
    try:
        import ntptime
        ntptime.settime()
        if utime.gmtime()[0] < 2025:
            raise RuntimeError("NTP no estableció una fecha válida")
        print("[NTP] Hora UTC sincronizada")
        return True
    except Exception as e:
        print("[NTP] Aviso: no se pudo sincronizar NTP:", e)
        return False
 
def obtener_iso8601():
    tm = utime.gmtime()
    if tm[0] < 2025:
        raise RuntimeError("Reloj sin sincronizar; no se puede crear captured_at")
    return "{:04d}-{:02d}-{:02d}T{:02d}:{:02d}:{:02d}{}".format(
        tm[0], tm[1], tm[2], tm[3], tm[4], tm[5], "Z"
    )
 
def generar_uuid_v4():
    b = bytearray(urandom.getrandbits(8) for _ in range(16))
    b[6] = (b[6] & 0x0F) | 0x40
    b[8] = (b[8] & 0x3F) | 0x80
    h = "".join("{:02x}".format(x) for x in b)
    return "{}-{}-{}-{}-{}".format(h[0:8], h[8:12], h[12:16], h[16:20], h[20:32])
 
def _parse_url(url):
    use_ssl = url.startswith("https://")
    sin_proto = url.split("://", 1)[1]
    if "/" in sin_proto:
        host_port, path = sin_proto.split("/", 1)
        path = "/" + path
    else:
        host_port, path = sin_proto, "/"
    if ":" in host_port:
        host, port_s = host_port.split(":", 1)
        port = int(port_s)
    else:
        host = host_port
        port = 443 if use_ssl else 80
    return use_ssl, host, port, path
 
def http_request(method, path, headers=None, body_chunks=None, timeout=15):
    """
    Cliente HTTP sobre sockets con soporte de envío por trozos (evita copiar
    buffers grandes de imagen en RAM).
    """
    use_ssl, host, port, base_path = _parse_url(FOG_BASE_URL)
    full_path = (base_path.rstrip("/") + path) if base_path != "/" else path
 
    req_headers = {
        "Host": "{}:{}".format(host, port),
        "Connection": "close",
    }
    if MACHINE_API_KEY:
        req_headers["X-Machine-Key"] = MACHINE_API_KEY
    if headers:
        req_headers.update(headers)
 
    total_len = 0
    if body_chunks:
        for chunk in body_chunks:
            total_len += len(chunk)
        req_headers["Content-Length"] = str(total_len)
 
    addr = socket.getaddrinfo(host, port)[0][-1]
    sock = socket.socket()
    sock.settimeout(timeout)
    try:
        try:
            sock.connect(addr)
        except OSError as e:
            raise OSError("No hay conexión con la API en {}:{} ({})".format(host, port, e))
        if use_ssl:
            sock = ssl.wrap_socket(sock, server_hostname=host)
 
        head_lines = ["{} {} HTTP/1.1".format(method, full_path)]
        for k, v in req_headers.items():
            head_lines.append("{}: {}".format(k, v))
        head_raw = ("\r\n".join(head_lines) + "\r\n\r\n").encode("utf-8")
 
        sock.sendall(head_raw)
        if body_chunks:
            for chunk in body_chunks:
                if isinstance(chunk, str):
                    sock.sendall(chunk.encode("utf-8"))
                else:
                    sock.sendall(chunk)
 
        resp = bytearray()
        while True:
            data = sock.recv(1024)
            if not data:
                break
            resp.extend(data)
    finally:
        try:
            sock.close()
        except Exception:
            pass
 
    raw_bytes = bytes(resp)
    sep = raw_bytes.find(b"\r\n\r\n")
    if sep == -1:
        raise RuntimeError("Respuesta HTTP malformada")
 
    header_block = raw_bytes[:sep].decode("utf-8", "ignore")
    body_bytes = raw_bytes[sep + 4:]
    status_line = header_block.split("\r\n", 1)[0]
    status_code = int(status_line.split(" ")[1])
 
    # Manejo simple de Transfer-Encoding: chunked si el servidor lo usa
    if "transfer-encoding: chunked" in header_block.lower():
        decoded = bytearray()
        idx = 0
        while idx < len(body_bytes):
            rn = body_bytes.find(b"\r\n", idx)
            if rn == -1:
                break
            size_hex = body_bytes[idx:rn].split(b";")[0].strip()
            chunk_sz = int(size_hex, 16)
            if chunk_sz == 0:
                break
            idx = rn + 2
            decoded.extend(body_bytes[idx:idx + chunk_sz])
            idx += chunk_sz + 2
        body_bytes = bytes(decoded)
 
    body_text = body_bytes.decode("utf-8", "ignore")
    try:
        body_json = ujson.loads(body_text) if body_text else {}
    except Exception:
        body_json = {"raw": body_text}
 
    return status_code, body_json
 
# ==============================================================================
# 8. ENDPOINTS DEL CONTRATO FIRMWARE <-> FOG API
# ==============================================================================
def api_get_session_state():
    code, data = http_request(
        "GET",
        "/api/v1/machines/{}/session-state".format(MACHINE_ID),
    )
    if code != 200:
        raise RuntimeError("Error session-state HTTP {}: {}".format(code, data))
    return data
 
def api_post_chamber_state(estado_camara):
    # Solo se usa para "OCCUPIED". "EMPTY" exige foto: ver api_verificar_cabina_con_camara().
    payload = ujson.dumps({"estado_camara": estado_camara})
    code, data = http_request(
        "POST",
        "/api/v1/machines/{}/chamber-state".format(MACHINE_ID),
        headers={"Content-Type": "application/json"},
        body_chunks=[payload],
    )
    if code == 409:
        # Sesión expiró o finalizó justo antes del reporte
        return None
    if code != 200:
        raise RuntimeError("Error chamber-state HTTP {}: {}".format(code, data))
    return data

def api_get_active_session_id():
    data = api_get_session_state()
    if data.get("estado_sesion") != "ACTIVE":
        return None
    session_id = data.get("id_sesion_maquina")
    if not session_id:
        raise RuntimeError("session-state ACTIVE sin id_sesion_maquina")
    return session_id
 
def api_verificar_cabina_con_camara(sensor_ocupado):
    """
    Envía una foto de la cabina a POST /machines/{id}/chamber-image junto con
    la lectura de la balanza. La API la compara con las referencias de cabina
    vacía y registra EMPTY solo si cámara y balanza coinciden; si no, OCCUPIED.
    Devuelve la respuesta (con estado_camara y deteccion_camara) o None si la
    sesión ya no está activa.
    """
    image_bytes = capturar_jpeg()
    boundary = "----DumpIoTCabina{}".format(urandom.getrandbits(32))
    chunks = [
        "--{}\r\n"
        'Content-Disposition: form-data; name="sensor_ocupado"\r\n\r\n'
        "{}\r\n".format(boundary, "true" if sensor_ocupado else "false"),
        "--{}\r\n"
        'Content-Disposition: form-data; name="image"; filename="cabina.jpg"\r\n'
        "Content-Type: image/jpeg\r\n\r\n".format(boundary),
        image_bytes,
        "\r\n--{}--\r\n".format(boundary),
    ]
    try:
        code, data = http_request(
            "POST",
            "/api/v1/machines/{}/chamber-image".format(MACHINE_ID),
            headers={"Content-Type": "multipart/form-data; boundary={}".format(boundary)},
            body_chunks=chunks,
            timeout=20,
        )
    finally:
        image_bytes = None
        chunks = None
        gc.collect()

    if code == 409 and _codigo_error(data) == "MACHINE_SESSION_NOT_ACTIVE":
        return None
    if code != 200:
        raise RuntimeError("Error chamber-image HTTP {}: {}".format(code, data))
    deteccion = data.get("deteccion_camara") or {}
    print("[CAM] Cabina: estado={} | cámara={} ({}% / umbral {}%) | balanza ocupada={}".format(
        data.get("estado_camara"),
        deteccion.get("estado"),
        deteccion.get("porcentaje_cambio"),
        deteccion.get("umbral_porcentaje"),
        sensor_ocupado,
    ))
    return data

def reportar_cabina_vacia():
    """
    Reporta que la balanza lee vacío. Devuelve la respuesta de la API (cuyo
    estado_camara puede seguir siendo OCCUPIED si la cámara ve algo) o None si
    la sesión ya no está activa.
    """
    if USAR_CAMARA_PARA_VACIO:
        return api_verificar_cabina_con_camara(sensor_ocupado=False)
    return api_post_chamber_state("EMPTY")

def _codigo_error(data):
    detail = data.get("detail") if isinstance(data, dict) else None
    if isinstance(detail, dict):
        return detail.get("code")
    return None

def build_multipart_chunks(boundary, metadata_json_str, image_bytes, machine_session_id=None):
    chunks = []
    if machine_session_id:
        chunks.append(
            "--{}\r\n"
            'Content-Disposition: form-data; name="machine_session_id"\r\n\r\n'
            "{}\r\n".format(boundary, machine_session_id)
        )
    chunks.append(
        "--{}\r\n"
        'Content-Disposition: form-data; name="metadata"\r\n'
        "Content-Type: application/json\r\n\r\n"
        "{}\r\n".format(boundary, metadata_json_str)
    )
    chunks.append(
        "--{}\r\n"
        'Content-Disposition: form-data; name="image"; filename="capture.jpg"\r\n'
        "Content-Type: image/jpeg\r\n\r\n".format(boundary)
    )
    chunks.append(image_bytes)
    chunks.append("\r\n--{}--\r\n".format(boundary))
    return chunks
 
class ErrorClasificacionNoConfirmada(Exception):
    pass

def api_enviar_clasificacion(metadata_dict, image_bytes, machine_session_id=None):
    """
    Envía con reintentos idempotentes (conservando mismo event_id, metadata e imagen).
    Si machine_session_id está presente, usa POST /api/v1/classifications/pending.
    De lo contrario, usa POST /api/v1/classifications.
    """
    boundary = "----DumpIoTBoundary{}".format(urandom.getrandbits(32))
    metadata_str = ujson.dumps(metadata_dict)
    chunks = build_multipart_chunks(boundary, metadata_str, image_bytes, machine_session_id)
    headers = {
        "Content-Type": "multipart/form-data; boundary={}".format(boundary)
    }
    endpoint = "/api/v1/classifications/pending" if machine_session_id else "/api/v1/classifications"
 
    ultimo_error = None
    for intento in range(1, MAX_REINTENTOS_HTTP + 1):
        try:
            print("[API] Enviando captura (intento {}/{}) event_id={}".format(
                intento, MAX_REINTENTOS_HTTP, metadata_dict["event_id"]
            ))
            code, data = http_request("POST", endpoint, headers=headers, body_chunks=chunks, timeout=25)
            if code in (200, 202):
                return code, data
            if 400 <= code < 500:
                raise ErrorClasificacionNoConfirmada(
                    "Error HTTP {} no recuperable: {}".format(code, data)
                )
            ultimo_error = RuntimeError("HTTP {}: {}".format(code, data))
        except ErrorClasificacionNoConfirmada:
            raise
        except Exception as e:
            ultimo_error = e
            print("[API] Fallo en intento {}: {}".format(intento, e))
            utime.sleep(2)
 
    raise ErrorClasificacionNoConfirmada(
        "No se pudo confirmar la clasificación tras {} intentos: {}".format(
            MAX_REINTENTOS_HTTP, ultimo_error
        )
    )

def api_esperar_revision_pending(pending_id, machine_session_id=None):
    """
    Consulta periódicamente GET /api/v1/classifications/pending/{pending_id}?machine_id=...
    hasta que status == COMPLETED o expire (410 / timeout).
    """
    t_inicio = utime.time()
    ultimo_heartbeat_ms = utime.ticks_ms()
    path = "/api/v1/classifications/pending/{}?machine_id={}".format(pending_id, MACHINE_ID)
 
    while (utime.time() - t_inicio) < TIMEOUT_PENDING_S:
        try:
            code, data = http_request("GET", path, timeout=10)
            if code == 200:
                st = data.get("status")
                if st == "COMPLETED" and data.get("result") is not None:
                    return data["result"]
                print("[API] Esperando confirmación del usuario en la app (status=PENDING)...")
            elif code == 410:
                print("[API] Revisión expirada (410 PENDING_OBJECT_EXPIRED).")
                return None
            else:
                print("[API] Respuesta inesperada consultando pending:", code, data)
        except Exception as e:
            print("[API] Error de red consultando pending:", e)
 
        ahora_ms = utime.ticks_ms()
        if machine_session_id and utime.ticks_diff(ahora_ms, ultimo_heartbeat_ms) >= INTERVALO_HEARTBEAT_S * 1000:
            try:
                respuesta = api_post_chamber_state("OCCUPIED")
                if respuesta is None:
                    print("[API] La sesión terminó antes del heartbeat OCCUPIED.")
            except Exception as e:
                print("[API] No se pudo enviar heartbeat OCCUPIED:", e)
            ultimo_heartbeat_ms = ahora_ms

        utime.sleep(POLL_PENDING_S)
 
    print("[API] Timeout esperando revisión humana.")
    return None
 
# ==============================================================================
# 9. LÓGICA DE DETECCIÓN LOCAL DE OBJETO EN CABINA
# ==============================================================================
sensor_inductivo = Pin(PIN_INDUCTIVO, Pin.IN)
 
def leer_inductivo():
    # Sensor NPN con diodo 1N5817: activo en LOW (0) -> True si detecta metal
    # Tomar 5 muestras rápidas para evitar ruido
    activos = 0
    for _ in range(5):
        if sensor_inductivo.value() == 0:
            activos += 1
        utime.sleep_ms(10)
    return activos >= 3
 
def leer_estado_objeto(balanza):
    """
    Devuelve (ocupada, peso_estable). Un peso inestable sobre el umbral se
    considera ocupado, pero no se clasifica hasta que se estabilice.
    """
    p1 = balanza.leer_gramos(5)
    if p1 < PESO_DETECTAR_G:
        return False, None
 
    utime.sleep_ms(450)
    p2 = balanza.leer_gramos(7)
    if p2 < PESO_DETECTAR_G:
        return False, None
 
    if abs(p2 - p1) <= TOLERANCIA_ESTABLE_G:
        return True, round((p1 + p2) / 2.0, 3)
 
    return True, None

class ErrorEstadoSeguro(Exception):
    pass
 
def esperar_cabina_vacia(balanza, machine_session_id=None):
    """
    Espera a que la cabina quede vacía. Con sesión QR, la balanza debe leer
    vacío y además la cámara debe confirmarlo en la API (chamber-image); la API
    queda con EMPTY registrado al volver. Con USAR_CAMARA_PARA_VACIO=False se
    reporta EMPTY solo con la balanza. Sin sesión (flujo clásico) solo se
    usa la balanza, porque la API no acepta estados sin sesión activa.
    Devuelve True si la API registró EMPTY y False si la sesión terminó o no
    había sesión (solo se usó la balanza).
    """
    inicio_ms = utime.ticks_ms()
    ultimo_heartbeat_ms = inicio_ms
    siguiente_foto_ms = inicio_ms
    aviso_camara_mostrado = False
    if machine_session_id:
        try:
            respuesta = api_post_chamber_state("OCCUPIED")
            if respuesta is None:
                print("[API] La sesión terminó antes del heartbeat OCCUPIED.")
                machine_session_id = None
        except Exception as e:
            print("[API] No se pudo enviar heartbeat OCCUPIED:", e)

    while True:
        try:
            peso = balanza.leer_gramos(5)
        except Exception as e:
            raise ErrorEstadoSeguro("Falló el HX711 al verificar la cabina: {}".format(e))

        ahora_ms = utime.ticks_ms()
        if peso < PESO_DETECTAR_G:
            if not machine_session_id:
                return False
            if utime.ticks_diff(ahora_ms, siguiente_foto_ms) >= 0:
                siguiente_foto_ms = utime.ticks_add(
                    ahora_ms, INTERVALO_VERIFICACION_CAMARA_S * 1000
                )
                try:
                    respuesta = reportar_cabina_vacia()
                    if respuesta is None:
                        print("[API] La sesión terminó; se verifica solo con la balanza.")
                        machine_session_id = None
                        continue
                    if respuesta.get("estado_camara") == "EMPTY":
                        return True
                    if not aviso_camara_mostrado:
                        print("[CAM] La balanza lee vacío pero la cámara aún ve algo en la cabina.")
                        aviso_camara_mostrado = True
                    # La foto ya registró OCCUPIED y sirve como heartbeat.
                    ultimo_heartbeat_ms = ahora_ms
                except Exception as e:
                    # Nunca asumir vacío si la cámara o la API fallan.
                    print("[CAM] No se pudo verificar la cabina con la cámara:", e)

        if utime.ticks_diff(ahora_ms, inicio_ms) >= TIMEOUT_CABINA_VACIA_S * 1000:
            raise ErrorEstadoSeguro(
                "La cabina no quedó vacía dentro de {} segundos".format(TIMEOUT_CABINA_VACIA_S)
            )
        if machine_session_id and utime.ticks_diff(ahora_ms, ultimo_heartbeat_ms) >= INTERVALO_HEARTBEAT_S * 1000:
            try:
                respuesta = api_post_chamber_state("OCCUPIED")
                if respuesta is None:
                    print("[API] La sesión terminó antes del heartbeat OCCUPIED.")
                    machine_session_id = None
            except Exception as e:
                print("[API] No se pudo enviar heartbeat OCCUPIED:", e)
            ultimo_heartbeat_ms = ahora_ms
        utime.sleep_ms(300)
 
# ==============================================================================
# 10. BUCLE PRINCIPAL DE OPERACIÓN
# ==============================================================================
def main():
    machine.freq(240000000)
    detener_servos()
    print("=== INICIANDO DUMP-IOT FIRMWARE ({}) ===".format(MACHINE_ID))
 
    balanza = HX711(PIN_HX711_DT, PIN_HX711_SCK, factor=FACTOR_HX711)
    print("[HX711] Tarando celda de carga (mantenga la cabina vacía)...")
    utime.sleep(1)
    balanza.tarar()
    print("[HX711] Tara lista. Offset:", balanza.offset)
 
    iniciar_camara()
    print("[CAM] Cámara inicializada.")
 
    conectar_wifi()
    print("[API] Servidor configurado:", FOG_BASE_URL)
    if not sincronizar_hora():
        detener_servos()
        raise RuntimeError("No se inicia la máquina sin una hora UTC sincronizada")

    if FOG_BASE_URL.startswith("http://"):
        print("[SEGURIDAD] HTTP sin cifrado: usar solo en una red local controlada.")

    session_id = None
    sesion_activa = not USE_QR_SESSION
    siguiente_consulta_sesion_ms = utime.ticks_ms()
    ultimo_heartbeat_camara_ms = 0
    siguiente_foto_cabina_ms = utime.ticks_ms()
    estado_camara_actual = "UNKNOWN"
 
    while True:
        try:
            gc.collect()
            consulta_sesion_en_esta_vuelta = False
 
            # Consultar periódicamente, no en cada vuelta de lectura del HX711.
            if USE_QR_SESSION:
                ahora_ms = utime.ticks_ms()
                if utime.ticks_diff(ahora_ms, siguiente_consulta_sesion_ms) >= 0:
                    nuevo_session_id = api_get_active_session_id()
                    consulta_sesion_en_esta_vuelta = True
                    siguiente_consulta_sesion_ms = utime.ticks_add(
                        ahora_ms, POLL_SESSION_S * 1000
                    )
                    if nuevo_session_id != session_id:
                        estado_camara_actual = "UNKNOWN"
                        ultimo_heartbeat_camara_ms = 0
                    session_id = nuevo_session_id
                    sesion_activa = session_id is not None

                if not sesion_activa:
                    print("[SESION] Máquina en IDLE. Esperando reserva QR...")
                    utime.sleep(POLL_SESSION_S)
                    continue
 
            # 2. Detectar presencia local. Mientras no haya sesión QR, no se acepta nada.
            ocupada, peso_g = leer_estado_objeto(balanza)
            if not ocupada:
                if USE_QR_SESSION:
                    # La balanza lee vacío: la cámara confirma (o no) con una foto.
                    # La foto también actúa como heartbeat del estado.
                    ahora_ms = utime.ticks_ms()
                    if estado_camara_actual == "EMPTY":
                        foto_vencida = (
                            utime.ticks_diff(ahora_ms, ultimo_heartbeat_camara_ms)
                            >= INTERVALO_HEARTBEAT_S * 1000
                        )
                    else:
                        foto_vencida = utime.ticks_diff(ahora_ms, siguiente_foto_cabina_ms) >= 0
                    if foto_vencida:
                        siguiente_foto_cabina_ms = utime.ticks_add(
                            ahora_ms, INTERVALO_VERIFICACION_CAMARA_S * 1000
                        )
                        respuesta = reportar_cabina_vacia()
                        if respuesta is None:
                            session_id = None
                            sesion_activa = False
                            siguiente_consulta_sesion_ms = utime.ticks_ms()
                            estado_camara_actual = "UNKNOWN"
                            continue
                        nuevo_estado = respuesta.get("estado_camara")
                        if nuevo_estado == "OCCUPIED" and estado_camara_actual != "OCCUPIED":
                            # Objeto bajo el umbral de peso o cambio de iluminación.
                            # No se clasifica: solo se bloquea EMPTY hasta revisar.
                            print("[CAM] La cámara ve algo que la balanza no detecta; revisar la cabina.")
                        estado_camara_actual = nuevo_estado
                        ultimo_heartbeat_camara_ms = ahora_ms
                utime.sleep_ms(200)
                continue
 
            if USE_QR_SESSION:
                ahora_ms = utime.ticks_ms()
                heartbeat_vencido = (
                    utime.ticks_diff(ahora_ms, ultimo_heartbeat_camara_ms)
                    >= INTERVALO_HEARTBEAT_S * 1000
                )
                if estado_camara_actual != "OCCUPIED" or heartbeat_vencido:
                    respuesta = api_post_chamber_state("OCCUPIED")
                    if respuesta is None:
                        session_id = None
                        sesion_activa = False
                        siguiente_consulta_sesion_ms = utime.ticks_ms()
                        estado_camara_actual = "UNKNOWN"
                        continue
                    estado_camara_actual = "OCCUPIED"
                    ultimo_heartbeat_camara_ms = ahora_ms

            if peso_g is None:
                utime.sleep_ms(200)
                continue

            # Revalidar la sesión inmediatamente antes de iniciar un ciclo físico.
            if USE_QR_SESSION and not consulta_sesion_en_esta_vuelta:
                nuevo_session_id = api_get_active_session_id()
                siguiente_consulta_sesion_ms = utime.ticks_add(
                    utime.ticks_ms(), POLL_SESSION_S * 1000
                )
                if nuevo_session_id is None:
                    session_id = None
                    sesion_activa = False
                    estado_camara_actual = "UNKNOWN"
                    continue
                if nuevo_session_id != session_id:
                    session_id = nuevo_session_id
                    estado_camara_actual = "UNKNOWN"
                    ultimo_heartbeat_camara_ms = 0
                    respuesta = api_post_chamber_state("OCCUPIED")
                    if respuesta is None:
                        session_id = None
                        sesion_activa = False
                        siguiente_consulta_sesion_ms = utime.ticks_ms()
                        estado_camara_actual = "UNKNOWN"
                        continue
                    estado_camara_actual = "OCCUPIED"
                    ultimo_heartbeat_camara_ms = utime.ticks_ms()
                sesion_activa = True

            print("\n[CICLO] Objeto detectado! Peso:", peso_g, "g")
 
            # 3. Leer sensor inductivo y capturar foto del mismo objeto
            metal = leer_inductivo()
            print("[SENSORES] Peso:", peso_g, "g | Metal detectado:", metal)
 
            image_bytes = capturar_jpeg()
            print("[CAM] Foto capturada:", len(image_bytes), "bytes")
 
            # 4. Construir evento con UUID único (idempotente para reintentos)
            event_id = generar_uuid_v4()
            metadata = {
                "event_id": event_id,
                "machine_id": MACHINE_ID,
                "weight_g": peso_g,
                "metal_detected": metal,
                "captured_at": obtener_iso8601(),
                "anonymous_session_id": None,
            }
 
            # 5. Enviar al backend Fog
            _, resp_data = api_enviar_clasificacion(
                metadata_dict=metadata,
                image_bytes=image_bytes,
                machine_session_id=session_id,
            )
 
            # Liberar memoria de imagen una vez recibida confirmación del servidor
            image_bytes = None
            gc.collect()
 
            # 6. Obtener decisión final
            resultado_final = None
            if USE_QR_SESSION and session_id:
                pending_id = resp_data.get("pending_id")
                print("[API] Objeto en revisión pendiente. pending_id:", pending_id)
                resultado_final = api_esperar_revision_pending(pending_id, session_id)
            else:
                resultado_final = resp_data
 
            # 7. Accionar mecanismos físicos según decisión
            if resultado_final and "decision" in resultado_final:
                ejecutar_accion_fisica(resultado_final["decision"])
            else:
                # Contingencia si expiró la revisión (410) o no hubo confirmación:
                # mantener mecanismo en estado seguro sin acreditar ni mover indebidamente
                print("[CONTINGENCIA] Sin decisión confirmada. Mecanismo en reposo seguro.")
                detener_servos()
 
            # 8. Confirmar con balanza + cámara que la cabina quedó vacía.
            #    La API registra EMPTY al aceptar la foto; no hay reporte JSON de EMPTY.
            print("[CICLO] Verificando que la cabina esté vacía (balanza + cámara)...")
            confirmada_por_camara = esperar_cabina_vacia(
                balanza, session_id if USE_QR_SESSION else None
            )
            if USE_QR_SESSION:
                if confirmada_por_camara:
                    estado_camara_actual = "EMPTY"
                    ultimo_heartbeat_camara_ms = utime.ticks_ms()
                else:
                    # La sesión terminó durante la espera.
                    session_id = None
                    sesion_activa = False
                    siguiente_consulta_sesion_ms = utime.ticks_ms()
                    estado_camara_actual = "UNKNOWN"
            utime.sleep_ms(400)
 
            print("[CICLO] Ciclo finalizado. Listo para siguiente objeto.\n")
 
        except ErrorEstadoSeguro as e:
            print("[FALLO SEGURO]", e)
            detener_servos()
            raise
        except ErrorClasificacionNoConfirmada as e:
            print("[FALLO SEGURO] Clasificación no confirmada; se detiene para evitar duplicados:", e)
            detener_servos()
            raise
        except Exception as e:
            print("[ERROR LOOP]", e)
            detener_servos()
            utime.sleep(3)
 
if __name__ == "__main__":
    main()