"""Viajes: de las muestras GPS normalizadas a viajes analizados.

1. ``puntos_desde_muestras``: junta los tags de cada marca temporal en un punto.
   Solo se usan posiciones con K=0 (las Q=1, diferidas, sí valen).
2. ``segmentar``: corta en viajes cuando pasan más de ``hueco_s`` sin posiciones.
3. ``analizar``: distancia, tiempos, velocidades y, con el modelo físico aplicado
   al perfil medido, los litros estimados y los indicadores de desgaste.
   Si el viaje coincide con una ruta GPX conocida, se simula esa ruta y se compara
   el tiempo real con el simulado (validación del modelo de dinámica).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .calidad import epoca, haversine_m

HUECO_S = 600.0       # 10 min sin posiciones = viaje nuevo
KM_MIN = 0.3
PUNTOS_MIN = 10
CAMPOS = {"Z400.GPS.latitud": "lat", "Z400.GPS.longitud": "lon", "Z400.GPS.altitud": "alt",
          "Z400.GPS.velocidad": "vel", "Z400.GPS.precision": "acc", "Z400.MOVIL.bateria": "batt"}


def es_simulado(fuente: str | None) -> bool:
    """True si los datos vienen del simulador del activo y no de la moto real.

    El simulador publica en ``uie/<usuario>/z400/telemetry`` (MQTT) o entra por HTTP con el
    dispositivo ``simulador``. La moto real (OwnTracks) usa ``owntracks/...`` o ``http/<u>/iphone``.
    Los viajes simulados se ven en el dashboard, pero no cuentan para el odómetro, el desgaste
    ni la validación: el gemelo no debe presentar como real lo que no lo es.
    """
    f = (fuente or "").lower()
    return f.endswith("/telemetry") or "simulador" in f or f == "sim"


@dataclass
class Punto:
    t: float
    lat: float
    lon: float
    alt: float | None
    vel: float | None   # km/h del GPS (None si no es fiable)
    q: int
    batt: float | None = None


def puntos_desde_muestras(muestras: list[dict]) -> tuple[list[Punto], dict]:
    """muestras: [{"ts", "fuente", "tags": [{"t","v","q","k"}]}]. Devuelve los puntos útiles
    ordenados y un recuento de calidad."""
    puntos, total, malas = [], 0, 0
    for m in muestras:
        total += 1
        d = {CAMPOS[x["t"]]: x for x in m["tags"] if x["t"] in CAMPOS}
        lat, lon = d.get("lat"), d.get("lon")
        if not lat or not lon or lat["k"] != 0 or lon["k"] != 0 or lat["v"] is None:
            malas += 1
            continue
        vel = d.get("vel")
        alt = d.get("alt")
        batt = d.get("batt")
        puntos.append(Punto(
            t=epoca(m["ts"]), lat=lat["v"], lon=lon["v"],
            alt=alt["v"] if alt and alt["k"] == 0 else None,
            vel=vel["v"] if vel and vel["k"] == 0 else None,
            q=max(lat["q"], lon["q"]),
            batt=batt["v"] if batt and batt["k"] == 0 else None,
        ))
    puntos.sort(key=lambda p: p.t)
    # quitar duplicados de marca temporal
    unicos = []
    for p in puntos:
        if not unicos or p.t > unicos[-1].t:
            unicos.append(p)
    return unicos, {"muestras": total, "descartadas": malas}


def segmentar(puntos: list[Punto], hueco_s: float = HUECO_S) -> list[list[Punto]]:
    viajes, actual = [], []
    for p in puntos:
        if actual and p.t - actual[-1].t > hueco_s:
            viajes.append(actual)
            actual = []
        actual.append(p)
    if actual:
        viajes.append(actual)
    return viajes


def _suavizar(x: np.ndarray, n: int) -> np.ndarray:
    if n <= 1 or len(x) < n:
        return x
    pad = n // 2
    return np.convolve(np.pad(x, (pad, n - 1 - pad), mode="edge"), np.ones(n) / n, mode="valid")


def perfil(puntos: list[Punto]) -> dict[str, np.ndarray]:
    """Perfil cinemático medido: tiempo, distancia, velocidad, pendiente, aceleración lateral."""
    t = np.array([p.t for p in puntos])
    # Suavizado de posiciones en una ventana de ~5 s: el ruido GPS (±5 m) alarga la distancia
    # y dispara la aceleración lateral cuando se muestrea cada segundo.
    paso = float(np.median(np.diff(t))) if len(t) > 1 else 1.0
    n = max(1, int(round(5.0 / max(paso, 0.5))))
    n = n if n % 2 else n + 1
    lat = _suavizar(np.array([p.lat for p in puntos]), n)
    lon = _suavizar(np.array([p.lon for p in puntos]), n)
    d = np.array([0.0] + [haversine_m(lat[i - 1], lon[i - 1], lat[i], lon[i]) for i in range(1, len(t))])
    s = np.cumsum(d)
    dt = np.diff(t, prepend=t[0])
    v_pos = np.where(dt > 0, d / np.where(dt > 0, dt, 1), 0.0)
    v_gps = np.array([p.vel / 3.6 if p.vel is not None else np.nan for p in puntos])
    # La velocidad del GPS (Doppler) es mejor que la derivada de las posiciones: se usa tal cual.
    # Suavizarla borra las frenadas (con muestras cada 2 s la energía de frenado caía un 60 %).
    v = np.where(np.isnan(v_gps), _suavizar(v_pos, 3), v_gps)

    alt = np.array([p.alt if p.alt is not None else np.nan for p in puntos], dtype=float)
    if np.isnan(alt).all():
        alt = np.zeros_like(t)
    else:
        idx = np.arange(len(alt))
        alt = np.interp(idx, idx[~np.isnan(alt)], alt[~np.isnan(alt)])
    # Pendiente sobre ventanas de ~100 m (la altitud GPS es ruidosa)
    pend = np.zeros_like(t)
    for i in range(len(t)):
        j0 = np.searchsorted(s, s[i] - 50)
        j1 = min(np.searchsorted(s, s[i] + 50), len(t) - 1)
        if s[j1] - s[j0] > 20:
            pend[i] = np.clip((alt[j1] - alt[j0]) / (s[j1] - s[j0]), -0.15, 0.15)

    # Aceleración lateral: v · dψ/dt, con el rumbo calculado entre posiciones
    x = np.radians(lon) * 6371000 * math.cos(math.radians(lat.mean()))
    y = np.radians(lat) * 6371000
    rumbo = np.unwrap(np.arctan2(np.gradient(y), np.gradient(x)))
    with np.errstate(invalid="ignore", divide="ignore"):
        dpsi = np.gradient(rumbo) / np.where(dt > 0, dt, 1)
    a_lat = np.clip(np.abs(v * dpsi), 0, 0.95 * 9.81)
    a_lat[v < 3] = 0.0
    return {"t": t, "s": s, "v": v, "pendiente": pend, "a_lat": a_lat, "alt": alt}


def coincide_ruta(puntos: list[Punto], archivo_gpx: Path, tol_m: float = 400, tol_long: float = 0.12) -> bool:
    from .ruta import cargar_gpx  # noqa: F401  (import perezoso)
    import xml.etree.ElementTree as ET
    pts = [(float(e.get("lat")), float(e.get("lon"))) for e in ET.parse(archivo_gpx).iter()
           if e.tag.endswith("trkpt") or e.tag.endswith("rtept")]
    if len(pts) < 2:
        return False
    largo = sum(haversine_m(*pts[i - 1], *pts[i]) for i in range(1, len(pts)))
    largo_viaje = sum(haversine_m(puntos[i - 1].lat, puntos[i - 1].lon, puntos[i].lat, puntos[i].lon)
                      for i in range(1, len(puntos)))
    return (haversine_m(puntos[0].lat, puntos[0].lon, *pts[0]) < tol_m
            and haversine_m(puntos[-1].lat, puntos[-1].lon, *pts[-1]) < tol_m
            and abs(largo_viaje - largo) / largo < tol_long)


# El GPS no ve la marcha ni las rpm. Se estima a qué régimen cambia el piloto a partir de lo fuerte
# que acelera: percentil 95 de la aceleración positiva (calibrado con el simulador, muestreo 1-2 s:
# tranquilo ≈ 1,4 m/s², normal ≈ 1,9, agresivo ≈ 3,0).
ACEL_P95 = [1.3, 1.9, 3.0]
RPM_CAMBIO = [4000.0, 5500.0, 9000.0]


def rpm_cambio_estimado(t: np.ndarray, v: np.ndarray) -> tuple[float, float]:
    dt = np.diff(t)
    a = np.diff(v) / np.where(dt > 0, dt, np.inf)
    pos = a[(a > 0.05) & (v[1:] > 2)]
    p95 = float(np.percentile(pos, 95)) if len(pos) >= 20 else ACEL_P95[1]
    return float(np.interp(p95, ACEL_P95, RPM_CAMBIO)), p95


PASO_MIN_S = 2.0  # el análisis usa como mucho una posición cada 2 s (rango validado del modelo)


def remuestrear(puntos: list[Punto], paso_min: float = PASO_MIN_S) -> list[Punto]:
    """Quita posiciones más juntas que ``paso_min``: a 1 Hz el ruido GPS infla la aceleración lateral."""
    salida = []
    for p in puntos:
        if not salida or p.t - salida[-1].t >= paso_min - 1e-6:
            salida.append(p)
    if puntos and salida[-1] is not puntos[-1]:
        salida.append(puntos[-1])
    return salida


def analizar(puntos: list[Punto], gemelo, factor_consumo: float, carpeta_rutas: Path | None = None) -> dict:
    """Resumen de un viaje con el modelo aplicado al perfil medido."""
    from dataclasses import replace

    from .dinamica import consumo_perfil
    from .escenarios import ESCENARIO_REFERENCIA

    n_originales = len(puntos)
    puntos = remuestrear(puntos)
    pf = perfil(puntos)
    masa = gemelo.moto.masa_kg + gemelo.masa_piloto
    rpm_cambio, acel_p95 = rpm_cambio_estimado(pf["t"], pf["v"])
    c1 = consumo_perfil(gemelo.moto, pf["t"], pf["v"], pf["pendiente"], masa, 1.0,
                        replace(ESCENARIO_REFERENCIA, rpm_cambio=rpm_cambio))
    km = float(pf["s"][-1] / 1000)
    dur = float(pf["t"][-1] - pf["t"][0])
    acc = np.gradient(pf["v"], pf["t"]) if len(pf["t"]) > 2 else np.zeros_like(pf["t"])
    ds = np.diff(pf["s"], prepend=0.0)
    neum_kj_km = float(np.sum((np.abs(masa * acc) + masa * pf["a_lat"]) * ds) / 1000 / km) if km > 0 else 0.0
    ref = gemelo.referencia()
    res = {
        "inicio": puntos[0].t, "fin": puntos[-1].t,
        "km": round(km, 3), "duracion_min": round(dur / 60, 2),
        "vel_media_kmh": round(km / (dur / 3600), 1) if dur > 0 else 0.0,
        "vel_max_kmh": round(float(np.max(pf["v"]) * 3.6), 1),
        "puntos": n_originales, "puntos_analizados": len(puntos), "diferidos": sum(p.q for p in puntos),
        "litros_modelo_f1": c1["litros"],
        "litros_estimados": c1["litros"] * factor_consumo,
        "km_l_estimado": km / (c1["litros"] * factor_consumo) if c1["litros"] > 0 else None,
        "freno_kj_km": c1["freno_kj_km"], "traccion_kj_km": c1["traccion_kj_km"], "neumatico_kj_km": neum_kj_km,
        "factor_neumatico": neum_kj_km / ref["neumatico_kj_km"],
        "factor_frenos": c1["freno_kj_km"] / ref["freno_kj_km"],
        "factor_cadena": c1["traccion_kj_km"] / ref["traccion_kj_km"],
        "acel_p95": round(acel_p95, 2), "rpm_cambio_estimado": round(rpm_cambio),
        "bateria_min": min((p.batt for p in puntos if p.batt is not None), default=None),
        "ruta_conocida": None, "tiempo_simulado_min": None,
    }
    if carpeta_rutas and carpeta_rutas.exists():
        from .ruta import cargar_gpx
        from .dinamica import resumen
        for gpx in sorted(carpeta_rutas.glob("*.gpx")):
            try:
                if coincide_ruta(puntos, gpx):
                    sim = resumen(gemelo.simular(cargar_gpx(gpx), ESCENARIO_REFERENCIA))
                    res["ruta_conocida"] = gpx.stem
                    res["tiempo_simulado_min"] = round(sim["tiempo_min"], 2)
                    break
            except Exception:  # noqa: BLE001 - un GPX roto no debe tirar el análisis
                continue
    return res
