"""Simulador del activo: hace de moto con el móvil encima.

Recorre una ruta GPX con el modelo físico del gemelo (velocidad, cota, tiempos) y
publica la posición como lo haría OwnTracks: mensajes ``location`` por MQTT en
``uie/<usuario>/z400/telemetry`` (o por HTTP al conector con ``--http``).

Modos:
- ``vivo``: se envía al ritmo real con marcas temporales de ahora. Con ``--factor``
  se acelera el envío (solo para pruebas: las primeras posiciones llegan con fecha
  pasada y pueden salir con Q=1).
- ``diferido``: el viaje ocurrió en el pasado y se envía de golpe, como cuando el
  móvil recupera cobertura y OwnTracks vacía su cola (los datos llegan con Q=1).

Anomalías para la demo (``--anomalias``): un corte de cobertura, una velocidad
fuera de rango, una posición con mala precisión y un salto de posición imposible.

Ejemplos:
    python -m servicios.simulador --modo vivo --desde-km 20 --hasta-km 23
    python -m servicios.simulador --modo diferido --estilo agresivo --anomalias
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

from servicios.comun import DATOS, TOPIC_TELEMETRIA, cliente_mqtt, env, registro
from gemelo_z400 import GemeloZ400, cargar_gpx, crear_escenario
from gemelo_z400.calidad import haversine_m

SERVICIO = "simulador"
log = registro(SERVICIO)
RUTA_DEFECTO = DATOS / "rutas" / "Samil - Oia (costa).gpx"


def puntos_gpx(archivo: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Latitud, longitud y distancia acumulada (m) de los puntos del GPX."""
    lat, lon = [], []
    for el in ET.parse(archivo).iter():
        if el.tag.endswith("trkpt") or el.tag.endswith("rtept"):
            lat.append(float(el.get("lat")))
            lon.append(float(el.get("lon")))
    s = [0.0]
    for i in range(1, len(lat)):
        s.append(s[-1] + haversine_m(lat[i - 1], lon[i - 1], lat[i], lon[i]))
    return np.array(lat), np.array(lon), np.array(s)


def generar_mensajes(archivo: Path, estilo: str, clima: str, carga: str, periodo_s: float,
                     t0: float, anomalias: bool, desde_km: float, hasta_km: float | None,
                     semilla: int = 7) -> list[dict]:
    """Telemetría simulada de la ruta como mensajes OwnTracks, con ruido GPS realista."""
    rnd = random.Random(semilla)
    g = GemeloZ400()
    df = g.simular(cargar_gpx(archivo), crear_escenario(estilo, clima, carga))
    lat, lon, s = puntos_gpx(archivo)
    escala = df["km"].iloc[-1] * 1000 / s[-1]  # la malla del modelo y el GPX miden casi lo mismo
    km, t, v, cota = (df[c].to_numpy() for c in ("km", "tiempo_s", "velocidad_kmh", "cota_m"))
    hasta_km = hasta_km if hasta_km is not None else km[-1]
    t_ini = float(np.interp(desde_km, km, t))
    t_fin = float(np.interp(hasta_km, km, t))

    mensajes = []
    tt = t_ini
    bateria = 87.0
    while tt <= t_fin:
        d = float(np.interp(tt, t, km)) * 1000 / escala
        la, lo = float(np.interp(d, s, lat)), float(np.interp(d, s, lon))
        la2, lo2 = float(np.interp(d + 5, s, lat)), float(np.interp(d + 5, s, lon))
        rumbo = (math.degrees(math.atan2((lo2 - lo) * math.cos(math.radians(la)), la2 - la)) + 360) % 360
        acc = max(3.0, rnd.gauss(6.0, 2.0))
        ruido = acc / 3 / 111_320
        bateria -= periodo_s * 0.004
        mensajes.append({
            "_type": "location", "tid": "Z4",
            "lat": round(la + rnd.gauss(0, ruido), 6),
            "lon": round(lo + rnd.gauss(0, ruido / math.cos(math.radians(la))), 6),
            "alt": int(round(float(np.interp(tt, t, cota)) + rnd.gauss(0, 3))),
            "vel": int(round(max(0.0, float(np.interp(tt, t, v)) + rnd.gauss(0, 1.0)))),
            "cog": int(round(rumbo)), "acc": int(round(acc)), "batt": int(bateria),
            "tst": int(round(t0 + (tt - t_ini))), "m": 2,
        })
        tt += periodo_s

    if anomalias and len(mensajes) > 60:
        n = len(mensajes)
        mensajes[n // 5]["vel"] = 412                     # velocidad imposible → K=30
        mensajes[2 * n // 5]["acc"] = 180                 # precisión mala → K=20 en lat/lon
        mensajes[3 * n // 5]["lat"] += 0.05               # salto de 5,5 km → K=50
        del mensajes[3 * n // 4: 3 * n // 4 + max(5, int(30 / periodo_s))]  # corte de cobertura de 30 s
        log.info("Anomalías insertadas: velocidad, precisión, salto y corte de cobertura")
    return mensajes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ruta", default=str(RUTA_DEFECTO))
    ap.add_argument("--modo", choices=["vivo", "diferido"], default="vivo")
    ap.add_argument("--estilo", default="normal", choices=["tranquilo", "normal", "agresivo"])
    ap.add_argument("--clima", default="seco", choices=["seco", "lluvia"])
    ap.add_argument("--carga", default="solo", choices=["solo", "con pasajero"])
    ap.add_argument("--periodo", type=float, default=2.0, help="segundos entre posiciones")
    ap.add_argument("--factor", type=float, default=1.0, help="aceleración del envío en modo vivo")
    ap.add_argument("--desde-km", type=float, default=0.0)
    ap.add_argument("--hasta-km", type=float, default=None)
    ap.add_argument("--hace-horas", type=float, default=3.0, help="modo diferido: cuándo empezó el viaje")
    ap.add_argument("--anomalias", action="store_true")
    ap.add_argument("--http", default="", help="URL del conector (p. ej. http://localhost:8081/owntracks)")
    a = ap.parse_args()

    t0 = time.time() - a.hace_horas * 3600
    msgs = generar_mensajes(Path(a.ruta), a.estilo, a.clima, a.carga, a.periodo, t0,
                            a.anomalias, a.desde_km, a.hasta_km)
    if a.modo == "vivo" and msgs:
        # La última posición lleva la hora a la que se enviará: con --factor > 1 las primeras
        # quedan en el pasado (nunca en el futuro) y la velocidad entre puntos sigue siendo real.
        duracion = msgs[-1]["tst"] - msgs[0]["tst"]
        desfase = time.time() + duracion / a.factor - msgs[-1]["tst"]
        for m in msgs:
            m["tst"] = int(round(m["tst"] + desfase))
    log.info("%d posiciones a enviar (%s, %s · %s · %s)", len(msgs), a.modo, a.estilo, a.clima, a.carga)

    enviar = None
    if a.http:
        cab = {"Content-Type": "application/json", "X-Limit-U": env("GD_USUARIO", "miguel"), "X-Limit-D": "simulador"}
        clave = env("HTTP_PASS_MOVIL")
        if clave:
            import base64
            cab["Authorization"] = "Basic " + base64.b64encode(f"{env('HTTP_USER_MOVIL', 'movil')}:{clave}".encode()).decode()

        def enviar(m):
            urllib.request.urlopen(urllib.request.Request(a.http, json.dumps(m).encode(), cab), timeout=10).read()
    else:
        cli = cliente_mqtt(SERVICIO, log)
        cli.loop_start()

        def enviar(m):
            cli.publish(TOPIC_TELEMETRIA, json.dumps(m), qos=1).wait_for_publish(10)

    inicio = time.time()
    for i, m in enumerate(msgs):
        if a.modo == "vivo":
            espera = (m["tst"] - msgs[0]["tst"]) / a.factor - (time.time() - inicio)
            if espera > 0:
                time.sleep(espera)
        enviar(m)
        if i % 50 == 0:
            log.info("Enviadas %d/%d · %s km/h", i + 1, len(msgs), m["vel"])
    log.info("Fin del recorrido")
    time.sleep(1)


if __name__ == "__main__":
    main()
