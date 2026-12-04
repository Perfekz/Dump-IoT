import network
import socket
import ssl
import ujson
import utime
import urandom
import gc
import camera
from machine import Pin, PWM
 
# ==============================================================================
# 1. CONFIGURACIÓN DE RED Y API (Ajustar antes de subir a la placa)
# ==============================================================================
WIFI_SSID = "POCO X8 Pro"
WIFI_PASSWORD = "Aa123456"
 
# IP LAN o dominio del servidor Fog (nunca usar localhost desde la ESP32)
FOG_BASE_URL = "http://10.177.251.7:8000"
MACHINE_ID = "RVM-01"
MACHINE_API_KEY = "clave-local-prueba-123"  # Debe coincidir con MACHINE_API_KEY en .env
 
# Modo de operación:
# True  -> Flujo QR completo (session-state, chamber-state, /classifications/pending + revisión en app)
# False -> Flujo clásico inmediato (/classifications sin sesión QR)
USE_QR_SESSION = True
 
# Desfase horario ISO 8601 (ej. "-05:00" para Panamá/Bogotá/Lima)
TIMEZONE_OFFSET = "-05:00"
 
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
FACTOR_HX711 = 200.0
 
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
POLL_SESSION_S = 3          # Espera entre consultas cuando sesión está IDLE
POLL_PENDING_S = 2          # Espera entre consultas mientras usuario confirma en app
TIMEOUT_PENDING_S = 600     # 10 minutos máximo de espera de revisión humana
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
def iniciar_camara():
    try:
        camera.deinit()
    except Exception:
        pass
    # Pines estándar ESP32-S3-CAM (OV3660 / OV2640)
    ok = camera.init(
        0,
        d0=11, d1=9, d2=8, d3=10, d4=12, d5=18, d6=17, d7=16,
        format=camera.JPEG,
        framesize=camera.FRAME_VGA,  # 640x480
        xclk_freq=camera.XCLK_20MHz,
        href=7, vsync=6, reset=-1, pwdn=-1,
        sioc=5, siod=4, xclk=15, pclk=13,
        fb_location=camera.PSRAM,
    )
    if not ok:
        raise RuntimeError("No se pudo inicializar la cámara OV3660")
    camera.quality(12)  # Buena calidad JPEG (< 8 MiB límite API)
 
def capturar_jpeg():
    # Descartar 2 frames viejos del buffer antes de capturar el actual
    for _ in range(2):
        _ = camera.capture()
        utime.sleep_ms(40)
    buf = camera.capture()
    if not buf or len(buf) < 100:
        raise RuntimeError("Captura JPEG vacía o inválida")
    return buf
 
# ==============================================================================
# 7. UTILIDADES: WIFI, NTP, UUID v4 Y CLIENTE HTTP/MULTIPART
# ==============================================================================
def conectar_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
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
        print("[NTP] Hora UTC sincronizada")
    except Exception as e:
        print("[NTP] Aviso: no se pudo sincronizar NTP:", e)
 
def obtener_iso8601():
    # Si NTP sincronizó, utime.gmtime() devuelve fecha real; si no, fallback válido
    tm = utime.gmtime()
    anio = tm[0] if tm[0] >= 2026 else 2026
    return "{:04d}-{:02d}-{:02d}T{:02d}:{:02d}:{:02d}{}".format(
        anio, tm[1], tm[2], tm[3], tm[4], tm[5], TIMEZONE_OFFSET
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
        sock.connect(addr)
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
    # estado_camara debe ser "EMPTY" o "OCCUPIED"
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
            # Errores no recuperables reintentando el mismo payload
            if code in (401, 409, 413, 415, 422):
                raise RuntimeError("Error HTTP {} no recuperable: {}".format(code, data))
            ultimo_error = RuntimeError("HTTP {}: {}".format(code, data))
        except Exception as e:
            ultimo_error = e
            print("[API] Fallo en intento {}: {}".format(intento, e))
            utime.sleep(2)
 
    raise ultimo_error
 
def api_esperar_revision_pending(pending_id):
    """
    Consulta periódicamente GET /api/v1/classifications/pending/{pending_id}?machine_id=...
    hasta que status == COMPLETED o expire (410 / timeout).
    """
    t_inicio = utime.time()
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
 
def esperar_objeto_estable(balanza):
    """
    Espera a que se deposite un objeto (> PESO_DETECTAR_G) y su peso se estabilice.
    Devuelve el peso estabilizado en gramos, o None si el objeto fue retirado.
    """
    p1 = balanza.leer_gramos(5)
    if p1 < PESO_DETECTAR_G:
        return None
 
    utime.sleep_ms(450)
    p2 = balanza.leer_gramos(7)
    if p2 < PESO_DETECTAR_G:
        return None
 
    if abs(p2 - p1) <= TOLERANCIA_ESTABLE_G:
        return round((p1 + p2) / 2.0, 3)
 
    return None
 
def esperar_cabina_vacia(balanza):
    while True:
        try:
            peso = balanza.leer_gramos(5)
            if peso < PESO_DETECTAR_G:
                return
        except Exception:
            pass
        utime.sleep_ms(300)
 
# ==============================================================================
# 10. BUCLE PRINCIPAL DE OPERACIÓN
# ==============================================================================
def main():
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
    sincronizar_hora()
 
    ultimo_heartbeat = 0
    estado_camara_actual = "EMPTY"
 
    while True:
        try:
            gc.collect()
            session_id = None
 
            # 1. Verificar sesión QR si está habilitado
            if USE_QR_SESSION:
                st = api_get_session_state()
                if st.get("estado_sesion") != "ACTIVE":
                    print("[SESION] Máquina en IDLE. Esperando reserva QR...")
                    utime.sleep(POLL_SESSION_S)
                    continue
 
                session_id = st.get("id_sesion_maquina")
 
                # Reportar estado EMPTY periódicamente cada 5 s (contrato: frescura < 15 s)
                ahora = utime.time()
                if (ahora - ultimo_heartbeat) >= INTERVALO_HEARTBEAT_S:
                    api_post_chamber_state("EMPTY")
                    ultimo_heartbeat = ahora
 
            # 2. Detectar presencia local en la cabina
            peso_g = esperar_objeto_estable(balanza)
            if peso_g is None:
                utime.sleep_ms(200)
                continue
 
            print("\n[CICLO] Objeto detectado! Peso:", peso_g, "g")
 
            # Reportar OCCUPIED inmediatamente antes de clasificar/accionar
            if USE_QR_SESSION and session_id:
                api_post_chamber_state("OCCUPIED")
                estado_camara_actual = "OCCUPIED"
 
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
                resultado_final = api_esperar_revision_pending(pending_id)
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
 
            # 8. Confirmar físicamente que la cabina quedó vacía antes de reportar EMPTY
            print("[CICLO] Verificando que la cabina esté vacía...")
            esperar_cabina_vacia(balanza)
            utime.sleep_ms(400)
 
            if USE_QR_SESSION and session_id:
                api_post_chamber_state("EMPTY")
                estado_camara_actual = "EMPTY"
                ultimo_heartbeat = utime.time()
 
            print("[CICLO] Ciclo finalizado. Listo para siguiente objeto.\n")
 
        except Exception as e:
            print("[ERROR LOOP]", e)
            detener_servos()
            utime.sleep(3)
 
if __name__ == "__main__":
    main()
