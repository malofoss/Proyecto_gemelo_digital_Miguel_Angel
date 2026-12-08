"""Utilidades comunes de los servicios: configuración, registro, MQTT y API REST."""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


def env(nombre: str, defecto: str = "") -> str:
    return os.environ.get(nombre, defecto)


USUARIO = env("GD_USUARIO", "miguel")
RAIZ_TOPIC = f"uie/{USUARIO}/z400"
TOPIC_TELEMETRIA = f"{RAIZ_TOPIC}/telemetry"     # entrada del simulador (formato OwnTracks)
TOPIC_TAGS = f"{RAIZ_TOPIC}/tags"                # muestras normalizadas V/Q/K
TOPIC_SISTEMA = f"{RAIZ_TOPIC}/sistema"          # latidos y estado de cada servicio
TOPIC_GD = f"{RAIZ_TOPIC}/gd"                    # salidas del gemelo (recomendación, alertas, viajes)
TOPIC_OWNTRACKS = "owntracks/#"                  # entrada del móvil real

RUNTIME = Path(env("GD_RUNTIME", str(RAIZ / "runtime")))
DATOS = Path(env("GD_DATOS", str(RAIZ / "datos")))


def registro(servicio: str) -> logging.Logger:
    """Registro en formato tipo syslog por la salida estándar (lo recoge Docker)."""
    logging.basicConfig(
        level=env("GD_LOG", "INFO"),
        format=f"%(asctime)s {servicio}[%(process)d]: %(levelname)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
        stream=sys.stdout,
    )
    return logging.getLogger(servicio)


def cliente_mqtt(servicio: str, log: logging.Logger, al_conectar=None, persistente: bool = False):
    """Cliente MQTT con credenciales propias, último deseo (LWT) y reconexión automática.

    Con ``persistente`` el identificador es fijo y la sesión no se limpia: mientras el
    servicio está caído, el broker le guarda los mensajes QoS 1 de sus suscripciones."""
    import paho.mqtt.client as mqtt

    if persistente:
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"gd-{servicio}", clean_session=False)
    else:
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"gd-{servicio}-{os.getpid()}")
    usuario = env(f"MQTT_USER_{servicio.upper()}", servicio)
    clave = env(f"MQTT_PASS_{servicio.upper()}")
    if clave:
        c.username_pw_set(usuario, clave)
    c.will_set(f"{TOPIC_SISTEMA}/{servicio}", json.dumps({"servicio": servicio, "estado": "caido"}),
               qos=1, retain=True)
    c.reconnect_delay_set(1, 30)

    def on_connect(cli, _u, _f, rc, _p=None):
        if rc == 0:
            log.info("Conectado al broker MQTT")
            if al_conectar:
                al_conectar(cli)
        else:
            log.error("El broker rechaza la conexión: %s", rc)

    def on_disconnect(_cli, _u, _f, rc, _p=None):
        log.warning("Desconectado del broker (%s); reintentando", rc)

    c.on_connect = on_connect
    c.on_disconnect = on_disconnect
    host, puerto = env("MQTT_HOST", "localhost"), int(env("MQTT_PORT", "1883"))
    while True:
        try:
            c.connect(host, puerto, keepalive=30)
            break
        except OSError as e:
            log.warning("Broker %s:%s no disponible (%s); reintento en 3 s", host, puerto, e)
            time.sleep(3)
    return c


def latido(cliente, servicio: str, info, periodo: float = 10.0) -> threading.Thread:
    """Publica cada `periodo` segundos el estado del servicio (retenido)."""
    from gemelo_z400.calidad import iso_utc

    def bucle():
        while True:
            datos = {"servicio": servicio, "estado": "ok", "ts": iso_utc(time.time())}
            datos.update(info())
            cliente.publish(f"{TOPIC_SISTEMA}/{servicio}", json.dumps(datos), qos=1, retain=True)
            time.sleep(periodo)

    h = threading.Thread(target=bucle, daemon=True)
    h.start()
    return h


def respuesta(datos=None, mensaje: str = "", errores: list | None = None, estado: str = "ok") -> dict:
    """Envoltura homogénea de la API REST: {estado, mensaje, datos, errores}."""
    return {"estado": estado, "mensaje": mensaje, "datos": datos, "errores": errores or []}


class Api:
    """Servidor HTTP mínimo (biblioteca estándar) con rutas GET y POST."""

    def __init__(self, puerto: int, log: logging.Logger):
        self.rutas_get, self.rutas_post = {}, {}
        self.puerto, self.log = puerto, log

    def get(self, ruta):
        def deco(f):
            self.rutas_get[ruta] = f
            return f
        return deco

    def post(self, ruta):
        def deco(f):
            self.rutas_post[ruta] = f
            return f
        return deco

    def arrancar(self) -> ThreadingHTTPServer:
        api = self

        class Manejador(BaseHTTPRequestHandler):
            def _enviar(self, codigo: int, cuerpo, tipo="application/json"):
                datos = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo, ensure_ascii=False, default=str).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", f"{tipo}; charset=utf-8")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

            def _despachar(self, rutas):
                url = urlparse(self.path)
                f = rutas.get(url.path)
                if f is None:
                    return self._enviar(404, respuesta(estado="error", mensaje="Ruta no encontrada"))
                params = {k: v[-1] for k, v in parse_qs(url.query).items()}
                cuerpo = b""
                if self.command == "POST":
                    cuerpo = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
                try:
                    codigo, salida = f(params, cuerpo, self.headers)
                except Exception as e:  # noqa: BLE001 - la API nunca debe caerse por una petición
                    api.log.exception("Error en %s", url.path)
                    codigo, salida = 500, respuesta(estado="error", mensaje=str(e))
                self._enviar(codigo, salida)

            def do_GET(self):
                self._despachar(api.rutas_get)

            def do_POST(self):
                self._despachar(api.rutas_post)

            def log_message(self, fmt, *args):
                api.log.debug("HTTP " + fmt, *args)

        srv = ThreadingHTTPServer(("0.0.0.0", self.puerto), Manejador)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.log.info("API REST escuchando en el puerto %s", self.puerto)
        return srv
