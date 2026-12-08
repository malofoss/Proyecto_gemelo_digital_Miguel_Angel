"""Normalización de la telemetría a tags con valor, calidad y coherencia (V/Q/K).

Entrada: un mensaje de posición con el formato de OwnTracks (``_type: location``),
que es el que envía el móvil y el que imita el simulador.
Salida: una muestra con su marca temporal UTC y una lista de tags
``{"t": tag, "v": valor, "q": Q, "k": K}``.

Reglas (ver datos/tags.json):
- Q = 1 si el dato llega con más de 120 s de retraso (venía guardado sin cobertura).
- K = 1 si falta el campo; 20 si la precisión GPS es peor que 50 m (afecta a lat/lon);
  30/40 fuera de rango con un 10 % de margen; 50 si la posición salta de forma
  imposible respecto a la anterior (> 250 km/h implícitos) o la marca temporal
  está más de 5 min en el futuro.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .catalogo import catalogo

RETRASO_DIFERIDO_S = 120.0
VEL_SALTO_KMH = 250.0
FUTURO_MAX_S = 300.0

K_OK, K_NO_INIC, K_SENSOR, K_ALTO, K_BAJO, K_INCOHERENTE = 0, 1, 20, 30, 40, 50


def iso_utc(t: float) -> str:
    """Época Unix → ISO 8601 en UTC con milisegundos y sufijo Z."""
    return datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def epoca(iso: str) -> float:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, h)))


def k_rango(v: float | None, spec: dict, margen: float) -> int:
    if v is None:
        return K_NO_INIC
    lo, hi = spec.get("min"), spec.get("max")
    if hi is not None:
        span = (hi - (lo or 0)) if lo is not None else abs(hi)
        if v > hi + margen * span:
            return K_ALTO
    if lo is not None:
        span = ((hi - lo) if hi is not None else abs(lo)) or 1.0
        if v < lo - margen * span:
            return K_BAJO
    return K_OK


@dataclass
class Normalizador:
    """Convierte mensajes OwnTracks en muestras V/Q/K. Guarda la última posición
    buena de cada fuente para detectar saltos imposibles."""
    cat: dict = field(default_factory=catalogo)
    ultima: dict = field(default_factory=dict)  # fuente -> (t, lat, lon)

    def normalizar(self, msg: dict, fuente: str, t_recepcion: float) -> dict | None:
        if msg.get("_type") != "location":
            return None
        margen = self.cat.get("margen_fuera_rango", 0.10)
        specs = {t["tag"]: t for t in self.cat["tags"]}
        tst = msg.get("tst")
        t_medida = float(tst) if isinstance(tst, (int, float)) else t_recepcion
        retraso = max(0.0, t_recepcion - t_medida)
        q = 1 if retraso > RETRASO_DIFERIDO_S else 0
        futuro = t_medida - t_recepcion > FUTURO_MAX_S

        tags = []
        for tag, spec in specs.items():
            campo = spec.get("campo_owntracks")
            if campo is None:
                continue
            v = msg.get(campo)
            v = float(v) if isinstance(v, (int, float)) else None
            tags.append({"t": tag, "v": v, "q": q, "k": k_rango(v, spec, margen)})
        tags.append({"t": "Z400.ENLACE.retraso", "v": round(retraso, 3), "q": q,
                     "k": k_rango(retraso, specs["Z400.ENLACE.retraso"], margen)})
        por_tag = {x["t"]: x for x in tags}

        # Precisión insuficiente: la posición no es fiable (fallo de sensor)
        acc = por_tag["Z400.GPS.precision"]
        if acc["v"] is not None and acc["k"] in (K_OK, K_ALTO) and acc["v"] > specs["Z400.GPS.precision"]["max"]:
            for t in ("Z400.GPS.latitud", "Z400.GPS.longitud"):
                if por_tag[t]["k"] == K_OK:
                    por_tag[t]["k"] = K_SENSOR

        # Coherencia temporal y espacial
        lat, lon = por_tag["Z400.GPS.latitud"], por_tag["Z400.GPS.longitud"]
        if futuro:
            for x in tags:
                x["k"] = K_INCOHERENTE
        elif lat["k"] == K_OK and lon["k"] == K_OK:
            prev = self.ultima.get(fuente)
            if prev and t_medida > prev[0]:
                d = haversine_m(prev[1], prev[2], lat["v"], lon["v"])
                if d / (t_medida - prev[0]) * 3.6 > VEL_SALTO_KMH:
                    lat["k"] = lon["k"] = K_INCOHERENTE
            if lat["k"] == K_OK:
                self.ultima[fuente] = (t_medida, lat["v"], lon["v"])

        return {"ts": iso_utc(t_medida), "ts_recepcion": iso_utc(t_recepcion),
                "fuente": fuente, "tags": tags}
