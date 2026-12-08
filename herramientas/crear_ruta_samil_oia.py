"""Genera datos/rutas/Samil - Oia (costa).gpx con el trazado real por la costa.

- Trazado: servidor público de OSRM (datos de OpenStreetMap), forzando el paso por la costa
  con puntos intermedios en Patos y Panxón (PO-325) y luego la PO-552 por Baiona hasta Oia.
- Altitud: API de elevación de Open-Meteo (modelo digital del terreno, sin clave).
- Límite de velocidad aproximado por punto: a partir de la velocidad que OSRM estima para cada
  tramo, redondeado a 30/40/50/70/90 km/h (se guarda como extensión <vlim> del GPX).

Uso:  .venv\\Scripts\\python herramientas\\crear_ruta_samil_oia.py
"""
from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.request
from pathlib import Path

PUNTOS = [  # (nombre, lat, lon): los de la ruta de Google Maps del usuario
    ("Playa de Samil", 42.2089827, -8.7765163),
    ("Punto intermedio 1 (PO-325)", 42.1623176, -8.8144313),
    ("Punto intermedio 2 (Baiona)", 42.1219472, -8.8521897),
    ("Oia", 42.0011129, -8.8769708),
]
SALIDA = Path(__file__).resolve().parent.parent / "datos" / "rutas" / "Samil - Oia (costa).gpx"
UA = {"User-Agent": "gemelo-digital-moto (proyecto universitario)"}


def get_json(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.loads(r.read().decode())


def dist(a, b) -> float:
    lat = math.radians((a[0] + b[0]) / 2)
    return math.hypot((b[0] - a[0]) * 111_320, (b[1] - a[1]) * 111_320 * math.cos(lat))


def main() -> None:
    coords = ";".join(f"{lon},{lat}" for _, lat, lon in PUNTOS)
    url = (f"https://router.project-osrm.org/route/v1/driving/{coords}"
           "?overview=full&geometries=geojson&annotations=distance,speed&continue_straight=true&steps=true")
    ruta = get_json(url)["routes"][0]
    # Rotondas, giros y cruces: ahí la moto tiene que bajar a ~25 km/h
    maniobras = [tuple(s["maneuver"]["location"][::-1]) for leg in ruta["legs"] for s in leg["steps"]
                 if s["maneuver"]["type"] in ("roundabout", "rotary", "roundabout turn", "turn", "end of road",
                                              "exit roundabout", "exit rotary", "merge", "on ramp", "off ramp")]
    print(f"{len(maniobras)} rotondas, giros y cruces")
    geo = [(lat, lon) for lon, lat in ruta["geometry"]["coordinates"]]
    velocidades = [v for leg in ruta["legs"] for v in leg["annotation"]["speed"]]
    print(f"OSRM: {ruta['distance'] / 1000:.1f} km, {len(geo)} puntos")

    # Remuestreo cada ~25 m conservando la velocidad estimada del tramo
    pts, acum = [(geo[0], velocidades[0])], 0.0
    for i in range(1, len(geo)):
        acum += dist(geo[i - 1], geo[i])
        if acum >= 25 or i == len(geo) - 1:
            pts.append((geo[i], velocidades[min(i - 1, len(velocidades) - 1)]))
            acum = 0.0

    # Altitud cada 4 puntos (~100 m), en bloques de 100 con pausa (la API limita la frecuencia),
    # e interpolación lineal para el resto
    muestras = list(range(0, len(pts), 4)) + ([len(pts) - 1] if (len(pts) - 1) % 4 else [])
    alt_m = []
    for k in range(0, len(muestras), 100):
        bloque = [pts[i] for i in muestras[k:k + 100]]
        lats = ",".join(f"{p[0][0]:.6f}" for p in bloque)
        lons = ",".join(f"{p[0][1]:.6f}" for p in bloque)
        for intento in range(5):
            try:
                alt_m += get_json(f"https://api.open-meteo.com/v1/elevation?latitude={lats}&longitude={lons}")["elevation"]
                break
            except urllib.error.HTTPError as e:
                if e.code != 429 or intento == 4:
                    raise
                time.sleep(15)
        time.sleep(3)
    alt = []
    for j in range(len(muestras) - 1):
        a, b = muestras[j], muestras[j + 1]
        for i in range(a, b):
            alt.append(alt_m[j] + (alt_m[j + 1] - alt_m[j]) * (i - a) / (b - a))
    alt.append(alt_m[-1])

    # Velocidad de referencia: la que OSRM estima para cada tramo, redondeada a valores típicos
    def limite(v_ms: float) -> int:
        kmh = v_ms * 3.6
        return min((30, 40, 50, 70, 90), key=lambda x: abs(x - kmh))

    lims = [limite(v) for _, v in pts]
    # Suavizado: el límite no cambia en tramos de menos de ~150 m
    n = 6
    lims = [max(set(lims[max(0, i - n):i + n + 1]), key=lims[max(0, i - n):i + n + 1].count) for i in range(len(lims))]
    # Rotondas y cruces: 25 km/h en los ~40 m alrededor de cada maniobra
    for i, (p, _) in enumerate(pts):
        if any(dist(p, m) < 40 for m in maniobras):
            lims[i] = 25

    filas = [f'<trkpt lat="{p[0][0]:.6f}" lon="{p[0][1]:.6f}"><ele>{a:.1f}</ele>'
             f"<extensions><vlim>{l}</vlim></extensions></trkpt>" for p, a, l in zip(pts, alt, lims)]
    gpx = ('<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="gemelo-z400">\n'
           "<trk><name>Samil - Oia (costa)</name><trkseg>\n" + "\n".join(filas) + "\n</trkseg></trk></gpx>\n")
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(gpx, encoding="utf-8")
    print(f"Guardado {SALIDA} · {len(pts)} puntos · altitud {min(alt):.0f}–{max(alt):.0f} m · "
          f"límites {sorted(set(lims))}")


if __name__ == "__main__":
    main()
