"""Servicio del gemelo Z400 (capas 4 y 5): modelos, viajes y recomendaciones.

- Se suscribe a las muestras normalizadas (``uie/<usuario>/z400/tags``). No habla
  con el activo: todo le llega por el conector.
- Al arrancar recupera del histórico del conector (API REST) lo que se perdió.
- Agrupa las posiciones en viajes. Al cerrar un viaje aplica el modelo físico al
  perfil medido (litros, desgaste), actualiza el odómetro estimado y los factores
  de uso, y vuelve a evaluar mantenimiento, validación y diagnóstico.
- Lazo de retorno: publica la recomendación al propietario en el tag
  ``GD.Z400.recomendacion`` (``.../gd/recomendacion``, retenido) y avisos en ``.../gd/alerta``.
- API REST: /api/estado, /api/viajes, /api/viaje?id=, /api/alertas, /api/salud.

Ejecutar: python -m servicios.gemelo
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path

from servicios.comun import (DATOS, RUNTIME, TOPIC_GD, TOPIC_TAGS, Api, cliente_mqtt, env, latido, registro,
                             respuesta)
from gemelo_z400 import GemeloZ400, diagnostico, mantenimiento, validacion
from gemelo_z400.calidad import iso_utc
from gemelo_z400.catalogo import catalogo, elemento_por_mantenimiento
from gemelo_z400.viajes import HUECO_S, KM_MIN, PUNTOS_MIN, analizar, es_simulado, puntos_desde_muestras, segmentar

SERVICIO = "gemelo"
log = registro(SERVICIO)
KM_MIN_FACTORES = 20.0   # km de viajes GPS necesarios para usar factores de uso medidos
TAGS_POSICION = "Z400.*"


def _json(x) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)


class Gemelo:
    def __init__(self, runtime: Path = RUNTIME, datos: Path = DATOS):
        self.datos, self.runtime = datos, runtime
        runtime.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(runtime / "gemelo.sqlite", check_same_thread=False)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS viajes (id TEXT PRIMARY KEY, fuente TEXT, inicio REAL, fin REAL, datos TEXT);
            CREATE TABLE IF NOT EXISTS alertas (ts TEXT, nivel TEXT, texto TEXT, datos TEXT);
            CREATE TABLE IF NOT EXISTS estado (clave TEXT PRIMARY KEY, valor TEXT);""")
        self.cerrojo = threading.RLock()
        self.buffers: dict[str, list[dict]] = {}
        self.ultima_rx: dict[str, float] = {}
        self.cierre_s = float(env("GEMELO_CIERRE_S", "600"))
        self.cliente = None
        self.mtimes: dict[str, float] = {}
        self.g = GemeloZ400(datos)
        self.estado: dict = {}
        self.textos_k = catalogo()["codigos_k"]

    # ---------- entrada ----------
    # Marca de recuperación: hasta qué recepción del conector está todo procesado (viajes cerrados)
    def marca(self) -> str:
        fila = self.db.execute("SELECT valor FROM estado WHERE clave='marca_recepcion'").fetchone()
        return json.loads(fila[0]) if fila else ""

    def _guardar_marca(self, cerradas: list[dict]) -> None:
        cand = max((m.get("ts_recepcion", "") for m in cerradas), default="")
        abiertas = [b[0].get("ts_recepcion", "") for b in self.buffers.values() if b]
        if abiertas:  # no saltarse lo que sigue en viajes abiertos
            cand = min(cand, min(abiertas))
        if cand > self.marca():
            self.db.execute("INSERT OR REPLACE INTO estado VALUES ('marca_recepcion', ?)", (json.dumps(cand),))
            self.db.commit()

    def recibir(self, muestra: dict, alertar: bool = True) -> None:
        with self.cerrojo:
            f = muestra["fuente"]
            buf = self.buffers.setdefault(f, [])
            if buf and muestra["ts"] > buf[-1]["ts"]:
                hueco = datetime.fromisoformat(muestra["ts"].replace("Z", "+00:00")).timestamp() - \
                        datetime.fromisoformat(buf[-1]["ts"].replace("Z", "+00:00")).timestamp()
                if hueco > HUECO_S:
                    self.cerrar(f)
                    buf = self.buffers.setdefault(f, [])
            buf.append(muestra)
            self.ultima_rx[f] = time.time()
        if alertar:
            for x in muestra["tags"]:
                if x["k"] != 0:
                    origen = " [simulador]" if es_simulado(muestra.get("fuente")) else ""
                    self.alerta("aviso", f"Dato descartado{origen}: {x['t']} = {x['v']} ({self.textos_k.get(str(x['k']), 'K=' + str(x['k']))})",
                                {"tag": x["t"], "v": x["v"], "q": x["q"], "k": x["k"], "ts_medida": muestra["ts"]})

    def alerta(self, nivel: str, texto: str, datos: dict | None = None) -> None:
        ts = iso_utc(time.time())
        with self.cerrojo:
            self.db.execute("INSERT INTO alertas VALUES (?,?,?,?)", (ts, nivel, texto, _json(datos or {})))
            self.db.commit()
        log.info("Alerta %s: %s", nivel, texto)
        if self.cliente:
            self.cliente.publish(f"{TOPIC_GD}/alerta", _json({"ts": ts, "nivel": nivel, "texto": texto, "datos": datos}), qos=1)

    # ---------- viajes ----------
    def cerrar(self, fuente: str) -> list[dict]:
        with self.cerrojo:
            muestras = self.buffers.pop(fuente, [])
            self.ultima_rx.pop(fuente, None)
        if not muestras:
            return []
        with self.cerrojo:
            self._guardar_marca(muestras)
        puntos, cal = puntos_desde_muestras(muestras)
        nuevos = []
        for tramo in segmentar(puntos):
            res = analizar(tramo, self.g, self.factor_consumo(), self.datos / "rutas")
            if res["km"] < KM_MIN or res["puntos"] < PUNTOS_MIN:
                log.info("Tramo descartado (%.2f km, %d puntos): moto parada o ruido", res["km"], res["puntos"])
                continue
            res["fuente"] = fuente
            res["simulado"] = es_simulado(fuente)
            res["muestras_total"], res["muestras_descartadas"] = cal["muestras"], cal["descartadas"]
            res["id"] = f"{datetime.fromtimestamp(res['inicio'], tz=timezone.utc):%Y%m%dT%H%M%SZ}-{fuente.split('/')[-1]}"
            paso = max(1, len(tramo) // 400)
            res["traza"] = [[round(p.lat, 6), round(p.lon, 6)] for p in tramo[::paso]]
            with self.cerrojo:
                self.db.execute("INSERT OR REPLACE INTO viajes VALUES (?,?,?,?,?)",
                                (res["id"], fuente, res["inicio"], res["fin"], _json(res)))
                self.db.commit()
            nuevos.append(res)
            log.info("Viaje %s: %.1f km en %.0f min, %.2f L estimados", res["id"], res["km"], res["duracion_min"],
                     res["litros_estimados"])
            if self.cliente:
                resumen = {k: v for k, v in res.items() if k != "traza"}
                self.cliente.publish(f"{TOPIC_GD}/viaje", _json(resumen), qos=1)
        if nuevos:
            self.recalcular()
        return nuevos

    def viajes(self) -> list[dict]:
        with self.cerrojo:
            filas = self.db.execute("SELECT datos FROM viajes ORDER BY inicio").fetchall()
        return [json.loads(f[0]) for f in filas]

    def revisar_cierres(self) -> None:
        ahora = time.time()
        for f, t in list(self.ultima_rx.items()):
            if ahora - t > self.cierre_s:
                log.info("Sin posiciones de %s desde hace %.0f s: cierro el viaje", f, ahora - t)
                self.cerrar(f)

    # ---------- modelos y servicio ----------
    def factor_consumo(self) -> float:
        rep = validacion.leer_repostajes(self.datos / "repostajes.csv")
        reales = [v for v in self.viajes() if not es_simulado(v.get("fuente"))]
        return validacion.validar(rep, reales, self.g.factor_consumo)["factor"]

    def recalcular(self) -> dict:
        with self.cerrojo:
            self.g = GemeloZ400(self.datos)  # relee ficha y estado (pueden cambiar desde el dashboard)
            todos = self.viajes()
            # Solo los viajes de la moto real cuentan para el odómetro, el desgaste y la validación
            viajes = [v for v in todos if not es_simulado(v.get("fuente"))]
            simulados = [v for v in todos if es_simulado(v.get("fuente"))]
            rep = validacion.leer_repostajes(self.datos / "repostajes.csv")
            val = validacion.validar(rep, viajes, self.g.factor_consumo)
            tiempos = validacion.validar_tiempos(viajes)

            lectura = self.g.estado["ultima_lectura"]
            f_lect = date.fromisoformat(lectura["fecha"])
            posteriores = [v for v in viajes
                           if datetime.fromtimestamp(v["inicio"], tz=timezone.utc).date() > f_lect]
            km_gps = sum(v["km"] for v in posteriores)
            odo_est = lectura["odometro_km"] + km_gps

            km_tot = sum(v["km"] for v in viajes)
            if km_tot >= KM_MIN_FACTORES:
                factores = {k: sum(v["km"] * v[f"factor_{k}"] for v in viajes) / km_tot
                            for k in ("neumatico", "frenos", "cadena")}
                fuente_f = f"medidos en {len(viajes)} viajes GPS ({km_tot:.0f} km)"
            else:
                factores = {"neumatico": 1.0, "frenos": 1.0, "cadena": 1.0}
                fuente_f = f"referencia (hacen falta {KM_MIN_FACTORES:.0f} km de viajes GPS; hay {km_tot:.1f})"

            estado_est = deepcopy(self.g.estado)
            estado_est["ultima_lectura"]["odometro_km"] = round(odo_est)
            mant_df = mantenimiento.evaluar(self.g.ficha, estado_est, factores, self.g.hoy())
            elems = elemento_por_mantenimiento()
            mant = mant_df.to_dict("records")
            for m in mant:
                m["elemento"] = elems.get(m["clave"], {}).get("id")
            ultimo = viajes[-1] if viajes else None
            diag = diagnostico.evaluar(mant, val, ultimo, self.g.hoy())

            principal = diag[0] if diag else None
            texto = principal["recomendacion"] if principal else "Todo en orden: no hay acciones pendientes."
            self.estado = {
                "ts": iso_utc(time.time()),
                "odometro_lectura": lectura, "km_gps_desde_lectura": round(km_gps, 1),
                "odometro_estimado": round(odo_est),
                "factores_uso": factores, "fuente_factores": fuente_f,
                "factor_consumo": val["factor"], "fuente_factor_consumo": val["fuente_factor"],
                "mantenimiento": mant, "recomendaciones": diag,
                "recomendacion": {"t": "GD.Z400.recomendacion", "v": texto[:255], "q": 0, "k": 0,
                                  "ts": iso_utc(time.time()), "nivel": principal["nivel"] if principal else "ok",
                                  "basado_en": principal["basado_en"] if principal else ""},
                "validacion_consumo": {k: val[k] for k in ("estado", "metricas", "intervalos", "factor")},
                "validacion_tiempos": tiempos,
                "viajes": len(viajes), "km_gps_total": round(km_tot, 1),
                "viajes_simulados": len(simulados), "km_simulados": round(sum(v["km"] for v in simulados), 1),
                "moto_conectada": bool(viajes),
            }
            self.db.execute("INSERT OR REPLACE INTO estado VALUES ('ultimo', ?)", (_json(self.estado),))
            self.db.commit()
        if self.cliente:
            self.cliente.publish(f"{TOPIC_GD}/recomendacion", _json(self.estado["recomendacion"]), qos=1, retain=True)
            self.cliente.publish(f"{TOPIC_GD}/recomendaciones", _json(diag), qos=1, retain=True)
        log.info("Estado recalculado: ODO estimado %s km · %s", self.estado["odometro_estimado"], texto)
        return self.estado

    def ficheros_cambiados(self) -> bool:
        cambio = False
        for nombre in ("estado_moto.json", "repostajes.csv", "ficha_tecnica.json"):
            p = self.datos / nombre
            m = p.stat().st_mtime if p.exists() else 0.0
            if self.mtimes.get(nombre) != m:
                cambio = cambio or nombre in self.mtimes
                self.mtimes[nombre] = m
        return cambio

    # ---------- recuperación desde el histórico del conector ----------
    def recuperar(self, url_conector: str) -> int:
        desde = self.marca()
        q = urllib.parse.urlencode({"tag": TAGS_POSICION, "desde_recepcion": desde, "limite": 200000})
        for intento in range(10):
            try:
                with urllib.request.urlopen(f"{url_conector}/api/historico?{q}", timeout=30) as r:
                    filas = json.loads(r.read())["datos"]
                break
            except OSError as e:
                log.warning("Conector no disponible para recuperar el histórico (%s); reintento", e)
                time.sleep(3)
        else:
            return 0
        muestras: dict[tuple, dict] = {}
        for f in filas:
            m = muestras.setdefault((f["ts"], f["fuente"]), {"ts": f["ts"], "fuente": f["fuente"],
                                                             "ts_recepcion": f["ts_recepcion"], "tags": []})
            m["tags"].append({"t": f["t"], "v": f["v"], "q": f["q"], "k": f["k"]})
        for m in sorted(muestras.values(), key=lambda m: m["ts"]):
            self.recibir(m, alertar=False)
        for fuente in list(self.buffers):
            self.cerrar(fuente)
        log.info("Recuperadas %d muestras recibidas después de %s", len(muestras), desde or "el principio")
        return len(muestras)

    # ---------- MQTT y API ----------
    def conectar_mqtt(self) -> None:
        def suscribir(cli):
            cli.subscribe(TOPIC_TAGS, qos=1)

        def on_message(_c, _u, m):
            if m.topic != TOPIC_TAGS:  # defensa: solo se procesan muestras normalizadas
                return
            try:
                muestra = json.loads(m.payload)
                if not {"ts", "fuente", "tags"} <= set(muestra):
                    raise ValueError("faltan campos")
                self.recibir(muestra)
            except Exception:  # noqa: BLE001
                log.exception("Muestra no válida en %s", m.topic)

        self.cliente = cliente_mqtt(SERVICIO, log, suscribir)
        self.cliente.on_message = on_message
        self.cliente.loop_start()
        latido(self.cliente, SERVICIO, lambda: {"viajes": len(self.viajes()),
                                                "viajes_abiertos": {f: len(b) for f, b in self.buffers.items()}})

    def api(self, puerto: int) -> Api:
        api = Api(puerto, log)

        @api.get("/api/estado")
        def estado(_p, _c, _h):
            return 200, respuesta(self.estado)

        @api.get("/api/viajes")
        def viajes(_p, _c, _h):
            return 200, respuesta([{k: v for k, v in x.items() if k != "traza"} for x in self.viajes()])

        @api.get("/api/viaje")
        def viaje(p, _c, _h):
            for x in self.viajes():
                if x["id"] == p.get("id"):
                    return 200, respuesta(x)
            return 404, respuesta(estado="error", mensaje="Viaje no encontrado")

        @api.get("/api/alertas")
        def alertas(p, _c, _h):
            with self.cerrojo:
                filas = self.db.execute("SELECT ts, nivel, texto, datos FROM alertas ORDER BY ts DESC LIMIT ?",
                                        (int(p.get("limite", 50)),)).fetchall()
            return 200, respuesta([{"ts": a, "nivel": b, "texto": c, "datos": json.loads(d)} for a, b, c, d in filas])

        @api.post("/api/recalcular")
        def recalc(_p, _c, _h):
            return 200, respuesta(self.recalcular(), "Recalculado")

        @api.get("/api/salud")
        def salud(_p, _c, _h):
            return 200, respuesta({"servicio": SERVICIO, "viajes": len(self.viajes()),
                                   "viajes_abiertos": {f: len(b) for f, b in self.buffers.items()},
                                   "mqtt": bool(self.cliente and self.cliente.is_connected())})

        api.arrancar()
        return api


def main():
    gd = Gemelo()
    gd.ficheros_cambiados()
    gd.recalcular()
    gd.api(int(env("GEMELO_PUERTO", "8082")))
    gd.recuperar(env("CONECTOR_URL", "http://localhost:8081"))
    gd.conectar_mqtt()
    gd.recalcular()  # publica la recomendación retenida nada más conectar
    ultimo_recalculo = time.time()
    while True:
        time.sleep(5)
        try:
            gd.revisar_cierres()
            if gd.ficheros_cambiados() or time.time() - ultimo_recalculo > 3600:
                gd.recalcular()
                ultimo_recalculo = time.time()
        except Exception:  # noqa: BLE001 - el bucle principal no debe morir
            log.exception("Error en el bucle principal")


if __name__ == "__main__":
    main()
