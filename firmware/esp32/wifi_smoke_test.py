import socket
import time

import network
import firmware_config as config

WIFI_TIMEOUT_MS = 20000
FOG_TIMEOUT_S = 8


def parse_fog_url(url):
    # "http://192.168.1.100:8000" -> ("192.168.1.100", 8000)
    if not url.startswith("http://"):
        raise ValueError("La prueba de Wi-Fi solo admite FOG_BASE_URL con http://")
    host_port = url[len("http://"):].split("/", 1)[0]
    if ":" in host_port:
        host, port = host_port.rsplit(":", 1)
        return host, int(port)
    return host_port, 80


FOG_HOST, FOG_PORT = parse_fog_url(config.FOG_BASE_URL)


def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)

    if not wlan.isconnected():
        wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)
        deadline = time.ticks_add(time.ticks_ms(), WIFI_TIMEOUT_MS)
        while not wlan.isconnected() and time.ticks_diff(
            deadline, time.ticks_ms()
        ) > 0:
            time.sleep_ms(250)

    if not wlan.isconnected():
        raise RuntimeError("Wi-Fi connection timed out")

    print("Wi-Fi connected; ESP32 IP:", wlan.ifconfig()[0])


def check_fog_health():
    client = socket.socket()
    client.settimeout(FOG_TIMEOUT_S)

    try:
        client.connect((FOG_HOST, FOG_PORT))
        request = (
            "GET /health HTTP/1.1\r\n"
            "Host: %s:%d\r\n"
            "Connection: close\r\n\r\n"
            % (FOG_HOST, FOG_PORT)
        ).encode()

        sent = 0
        while sent < len(request):
            count = client.send(request[sent:])
            if count <= 0:
                raise OSError("Socket closed while sending health request")
            sent += count

        response = b""
        while True:
            chunk = client.recv(256)
            if not chunk:
                break
            response += chunk

        status_line = response.split(b"\r\n", 1)[0]
        if b" 200 " not in status_line:
            raise RuntimeError(
                "Fog health check failed: %s" % status_line.decode()
            )

        body_start = response.find(b"\r\n\r\n")
        body = response[body_start + 4 :] if body_start >= 0 else b""
        print("Fog API health:", body.decode())
    finally:
        client.close()


connect_wifi()
check_fog_health()
