"""Prueba de integración de extremo a extremo sin Docker (aceptación en fábrica con el simulador).

Levanta un broker MQTT en Python (amqtt), el conector y el gemelo como procesos, envía un
tramo simulado con anomalías y comprueba: muestras en el histórico, alertas por K≠0, viaje
cerrado, recomendación retenida y recuperación del histórico al reiniciar el gemelo.
REQ-0003, REQ-0017, REQ-0020, REQ-0025, REQ-0040, REQ-0042, REQ-0062.
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
amqtt = pytest.importorskip("amqtt")
mqtt = pytest.importorskip("paho.mqtt.client")


def puerto_libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def esperar(cond, t=40):
    fin = time.time() + t
    while time.time() < fin:
        try:
            r = cond()
            if r:
                return r
        except OSError:
            pass
        time.sleep(0.5)
    raise AssertionError("tiempo de espera agotado")


def get(url):
    with urllib.request.urlopen(url, timeout=3) as r:
        return json.loads(r.read())["datos"]


@pytest.fixture(scope="module")
def sistema(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("e2e")
    pm, pc, pg = puerto_libre(), puerto_libre(), puerto_libre()
    (tmp / "broker.yaml").write_text(
        f"listeners:\n  default:\n    type: tcp\n    bind: 127.0.0.1:{pm}\n"
        "plugins:\n  amqtt.plugins.authentication.AnonymousAuthPlugin:\n    allow_anonymous: true\n")
    env = dict(os.environ, MQTT_HOST="127.0.0.1", MQTT_PORT=str(pm), CONECTOR_PUERTO=str(pc), GEMELO_PUERTO=str(pg),
               CONECTOR_URL=f"http://127.0.0.1:{pc}", GEMELO_CIERRE_S="4", PYTHONPATH=str(RAIZ))
    procs = {}

    def lanzar(nombre, args, runtime=None):
        e = dict(env, GD_RUNTIME=str(tmp / (runtime or nombre)))
        procs[nombre] = subprocess.Popen(args, cwd=RAIZ, env=e, stdout=open(tmp / f"{nombre}.log", "w"),
                                         stderr=subprocess.STDOUT)

    lanzar("broker", [sys.executable, "-m", "amqtt.scripts.broker_script", "-c", str(tmp / "broker.yaml")])
    time.sleep(2)
    lanzar("conector", [sys.executable, "-m", "servicios.conector"])
    esperar(lambda: get(f"http://127.0.0.1:{pc}/api/salud")["mqtt"])
    lanzar("gemelo", [sys.executable, "-m", "servicios.gemelo"])
    esperar(lambda: get(f"http://127.0.0.1:{pg}/api/salud")["mqtt"])
    yield {"pm": pm, "pc": pc, "pg": pg, "env": env, "lanzar": lanzar, "procs": procs, "tmp": tmp}
    for p in procs.values():
        p.terminate()


def test_extremo_a_extremo(sistema):
    pm, pc, pg, env = sistema["pm"], sistema["pc"], sistema["pg"], sistema["env"]
    recibidos = []
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="prueba-observador")
    c.on_message = lambda _c, _u, m: recibidos.append((m.topic, json.loads(m.payload)))
    c.connect("127.0.0.1", pm)
    c.subscribe("uie/miguel/z400/#")
    c.loop_start()

    r = subprocess.run([sys.executable, "-m", "servicios.simulador", "--modo", "vivo", "--factor", "40",
                        "--desde-km", "0", "--hasta-km", "6", "--anomalias"],
                       cwd=RAIZ, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr

    # Muestras normalizadas en el bus y en el histórico (REQ-0003, REQ-0017)
    esperar(lambda: get(f"http://127.0.0.1:{pc}/api/salud")["muestras_historico"] > 1000)
    assert any(t.endswith("/tags") for t, _ in recibidos)
    # Alertas por K≠0 (REQ-0042)
    alertas = esperar(lambda: [a for a in get(f"http://127.0.0.1:{pg}/api/alertas?limite=100") if "412" in a["texto"]])
    assert alertas
    # Viaje cerrado por inactividad (REQ-0020) y recomendación retenida (REQ-0040)
    viajes = esperar(lambda: get(f"http://127.0.0.1:{pg}/api/viajes"))
    assert len(viajes) == 1 and 5.5 < viajes[0]["km"] < 6.5 and viajes[0]["simulado"]
    # El viaje simulado no cuenta como de la moto real: ni odómetro ni desgaste (REQ-0024)
    est = esperar(lambda: (lambda e: e if e.get("viajes_simulados") == 1 else None)(get(f"http://127.0.0.1:{pg}/api/estado")))
    assert est["moto_conectada"] is False and est["viajes"] == 0 and est["km_gps_desde_lectura"] == 0
    assert esperar(lambda: [p for t, p in recibidos if t.endswith("/gd/recomendacion")])[-1]["t"] == "GD.Z400.recomendacion"
    # Latidos de los servicios (REQ-0062)
    assert esperar(lambda: {p["servicio"] for t, p in recibidos if "/sistema/" in t} >= {"conector", "gemelo"})

    # Latencias medidas (REQ-0017 < 1 s hasta el bus; REQ-0042 < 2 s hasta la alerta)
    pub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="prueba-latencia")
    pub.connect("127.0.0.1", pm)
    pub.loop_start()
    lat = []
    for i in range(5):
        time.sleep(1.1)  # marcas de segundo distintas: dos posiciones en el mismo segundo son un duplicado
        n0 = len(recibidos)
        t0 = time.time()
        msg = {"_type": "location", "lat": 42.0 + i * 0.3, "lon": -8.8, "alt": 5, "vel": 999, "cog": 0, "acc": 5,
               "batt": 80, "tst": int(t0)}
        pub.publish("uie/miguel/z400/telemetry", json.dumps(msg), qos=1).wait_for_publish(5)
        t_tags = esperar(lambda: next((time.time() for t, p in recibidos[n0:] if t.endswith("/tags")), None), 10)
        t_alerta = esperar(lambda: next((time.time() for t, p in recibidos[n0:]
                                         if t.endswith("/gd/alerta") and "999" in p["texto"]), None), 10)
        lat.append((t_tags - t0, t_alerta - t0))
    pub.loop_stop()
    (RAIZ / "tests" / "resultados").mkdir(exist_ok=True)
    (RAIZ / "tests" / "resultados" / "latencias.json").write_text(json.dumps(
        {"bus_s_max": max(a for a, _ in lat), "alerta_s_max": max(b for _, b in lat), "n": len(lat)}, indent=2))
    assert max(a for a, _ in lat) < 1.0 and max(b for _, b in lat) < 2.0

    # Recuperación: con el gemelo parado llega otro viaje; al arrancar lo recupera del histórico (REQ-0025)
    sistema["procs"]["gemelo"].terminate()
    sistema["procs"]["gemelo"].wait(10)
    r = subprocess.run([sys.executable, "-m", "servicios.simulador", "--modo", "diferido", "--hace-horas", "1",
                        "--desde-km", "10", "--hasta-km", "14"], cwd=RAIZ, env=env, capture_output=True, timeout=120)
    assert r.returncode == 0
    time.sleep(2)
    sistema["lanzar"]("gemelo", [sys.executable, "-m", "servicios.gemelo"], runtime="gemelo")
    viajes = esperar(lambda: (lambda v: v if len(v) == 2 else None)(get(f"http://127.0.0.1:{pg}/api/viajes")))
    assert viajes[1]["diferidos"] > 0  # llegó con Q=1, como lo mandaría OwnTracks al recuperar cobertura
    c.loop_stop()
