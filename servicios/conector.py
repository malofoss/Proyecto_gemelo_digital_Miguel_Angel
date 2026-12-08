"""Conector externo del gemelo Z400 (capa 2).

Es el único componente que habla con el activo:
- Recibe la telemetría del móvil por MQTT (OwnTracks, ``owntracks/#``) o por HTTP
  (OwnTracks en modo HTTP, ``POST /owntracks``), y la del simulador por MQTT
  (``uie/<usuario>/z400/telemetry``). Las tres entradas usan el mismo contrato:
  el mensaje ``location`` de OwnTracks.
- Guarda primero el mensaje en bruto en el lago de datos (JSONL por día) y
  después lo normaliza a tags V/Q/K con marca temporal UTC.
- Guarda las muestras en el histórico (SQLite) y las publica en ``.../tags``.
- Ofrece el histórico por API REST: ``GET /api/historico`` (filtros tag, desde, hasta y
  desde_recepcion, que usa el gemelo para recuperar lo que se perdió), ``/api/ultimo``, ``/api/salud``.

Ejecutar: python -m servicios.conector
"""
from __future__ import annotations

import base64
import json
import sqlite3
import threading
import time
from pathlib import Path

from servicios.comun import (RUNTIME, TOPIC_OWNTRACKS, TOPIC_TAGS, TOPIC_TELEMETRIA, Api, cliente_mqtt,
                             env, latido, registro, respuesta)
from gemelo_z400.calidad import Normalizador, iso_utc

SERVICIO = "conector"
log = registro(SERVICIO)


class Lago:
    """Lago de datos: cada mensaje recibido, tal cual, una línea JSON por mensaje y un fichero por día UTC."""

    def __init__(self, carpeta: Path):
        self.carpeta = carpeta
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self._cerrojo = threading.Lock()

    def guardar(self, canal: str, origen: str, cuerpo: bytes, t: float) -> None:
        linea = json.dumps({"recibido": iso_utc(t), "canal": canal, "origen": origen,
                            "payload": cuerpo.decode("utf-8", errors="replace")}, ensure_ascii=False)
        with self._cerrojo, open(self.carpeta / f"{iso_utc(t)[:10]}.jsonl", "a", encoding="utf-8") as f:
            f.write(linea + "\n")


class Historico:
    """Histórico de señales (historian) en SQLite. Una fila por tag y marca temporal."""

    def __init__(self, ruta: Path):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(ruta, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS muestras (
            ts TEXT NOT NULL, tag TEXT NOT NULL, v REAL, q INTEGER NOT NULL, k INTEGER NOT NULL,
            fuente TEXT NOT NULL, ts_recepcion TEXT NOT NULL,
            PRIMARY KEY (ts, tag, fuente))""")
        self.db.execute("CREATE INDEX IF NOT EXISTS i_tag_ts ON muestras(tag, ts)")
        self.db.execute("CREATE INDEX IF NOT EXISTS i_recepcion ON muestras(ts_recepcion)")
        self.db.commit()
        self._cerrojo = threading.Lock()

    def guardar(self, muestra: dict) -> int:
        filas = [(muestra["ts"], x["t"], x["v"], x["q"], x["k"], muestra["fuente"], muestra["ts_recepcion"])
                 for x in muestra["tags"]]
        with self._cerrojo:
            cur = self.db.executemany("INSERT OR IGNORE INTO muestras VALUES (?,?,?,?,?,?,?)", filas)
            self.db.commit()
        return cur.rowcount  # 0 si la muestra ya estaba (reenvío de OwnTracks)

    def consultar(self, tag: str | None, desde: str | None, hasta: str | None, limite: int,
                  desde_recepcion: str | None = None) -> list[dict]:
        sql = "SELECT ts, tag, v, q, k, fuente, ts_recepcion FROM muestras WHERE 1=1"
        args: list = []
        if desde_recepcion:
            sql += " AND ts_recepcion > ?"
            args.append(desde_recepcion)
        if tag:
            sql += " AND tag LIKE ?"
            args.append(tag.replace("*", "%"))
        if desde:
            sql += " AND ts >= ?"
            args.append(desde)
        if hasta:
            sql += " AND ts <= ?"
            args.append(hasta)
        sql += " ORDER BY ts LIMIT ?"
        args.append(limite)
        with self._cerrojo:
            filas = self.db.execute(sql, args).fetchall()
        return [dict(zip(("ts", "t", "v", "q", "k", "fuente", "ts_recepcion"), f)) for f in filas]

    def ultimo(self) -> list[dict]:
        with self._cerrojo:
            filas = self.db.execute("""SELECT m.ts, m.tag, m.v, m.q, m.k, m.fuente FROM muestras m
                JOIN (SELECT tag, MAX(ts) ts FROM muestras GROUP BY tag) u ON m.tag=u.tag AND m.ts=u.ts""").fetchall()
        return [dict(zip(("ts", "t", "v", "q", "k", "fuente"), f)) for f in filas]

    def contar(self) -> int:
        with self._cerrojo:
            return self.db.execute("SELECT COUNT(*) FROM muestras").fetchone()[0]


class Conector:
    def __init__(self, runtime: Path = RUNTIME):
        self.lago = Lago(runtime / "lago")
        self.hist = Historico(runtime / "historico.sqlite")
        self.norm = Normalizador()
        self.cliente = None
        self.recibidos = 0
        self.ultima_recepcion: str | None = None

    def procesar(self, canal: str, origen: str, cuerpo: bytes, t: float | None = None) -> dict | None:
        """Pipeline común a MQTT y HTTP: lago → normalización → histórico → bus."""
        t = time.time() if t is None else t
        self.lago.guardar(canal, origen, cuerpo, t)  # primero, el dato en bruto
        self.recibidos += 1
        self.ultima_recepcion = iso_utc(t)
        try:
            msg = json.loads(cuerpo)
        except (ValueError, UnicodeDecodeError):
            log.warning("Mensaje no JSON de %s (guardado en el lago)", origen)
            return None
        if isinstance(msg, list):  # OwnTracks HTTP puede agrupar mensajes
            ultima = None
            for m in msg:
                ultima = self._uno(m, origen, t) or ultima
            return ultima
        return self._uno(msg, origen, t)

    def _uno(self, msg, origen, t):
        if not isinstance(msg, dict):
            return None
        muestra = self.norm.normalizar(msg, origen, t)
        if muestra is None:
            return None
        nuevas = self.hist.guardar(muestra)
        if nuevas and self.cliente is not None:
            self.cliente.publish(TOPIC_TAGS, json.dumps(muestra), qos=1)
        malas = [x["t"] for x in muestra["tags"] if x["k"] != 0]
        if malas:
            log.info("Muestra %s con K≠0 en %s", muestra["ts"], ", ".join(malas))
        return muestra

    # ---------- MQTT ----------
    def conectar_mqtt(self):
        def suscribir(cli):
            cli.subscribe([(TOPIC_OWNTRACKS, 1), (TOPIC_TELEMETRIA, 1)])

        def on_message(_c, _u, m):
            self.procesar("mqtt", m.topic, m.payload)

        self.cliente = cliente_mqtt(SERVICIO, log, suscribir, persistente=True)
        self.cliente.on_message = on_message
        self.cliente.loop_start()
        latido(self.cliente, SERVICIO, lambda: {"recibidos": self.recibidos,
                                                "ultima_recepcion": self.ultima_recepcion,
                                                "muestras_historico": self.hist.contar()})

    # ---------- API REST ----------
    def api(self, puerto: int) -> Api:
        api = Api(puerto, log)
        usuario_http, clave_http = env("HTTP_USER_MOVIL", "movil"), env("HTTP_PASS_MOVIL")

        @api.post("/owntracks")
        def owntracks(_p, cuerpo, cabeceras):
            if clave_http:
                esperado = "Basic " + base64.b64encode(f"{usuario_http}:{clave_http}".encode()).decode()
                if cabeceras.get("Authorization") != esperado:
                    return 401, respuesta(estado="error", mensaje="Credenciales no válidas")
            origen = f"http/{cabeceras.get('X-Limit-U', 'movil')}/{cabeceras.get('X-Limit-D', 'iphone')}"
            self.procesar("http", origen, cuerpo)
            return 200, []  # OwnTracks espera una lista JSON

        @api.get("/api/historico")
        def historico(p, _c, _h):
            datos = self.hist.consultar(p.get("tag"), p.get("desde"), p.get("hasta"),
                                        min(int(p.get("limite", 20000)), 200000), p.get("desde_recepcion"))
            return 200, respuesta(datos, f"{len(datos)} muestras")

        @api.get("/api/ultimo")
        def ultimo(_p, _c, _h):
            return 200, respuesta(self.hist.ultimo())

        @api.get("/api/salud")
        def salud(_p, _c, _h):
            return 200, respuesta({"servicio": SERVICIO, "recibidos": self.recibidos,
                                   "ultima_recepcion": self.ultima_recepcion,
                                   "muestras_historico": self.hist.contar(),
                                   "mqtt": bool(self.cliente and self.cliente.is_connected())})

        api.arrancar()
        return api


def main():
    c = Conector()
    c.api(int(env("CONECTOR_PUERTO", "8081")))
    c.conectar_mqtt()
    log.info("Conector en marcha (lago y histórico en %s)", RUNTIME)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
