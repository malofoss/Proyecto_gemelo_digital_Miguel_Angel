"""Rutas para el gemelo: sintéticas (tipo Vigo) o importadas desde un GPX.

Una ruta se discretiza en una malla de distancia con paso ``ds`` metros. En cada
punto se guarda la cota, la pendiente, el radio de curva, el límite de velocidad
y si hay una parada (semáforo, stop, rotonda con ceda...).
"""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import numpy as np

DS = 5.0  # paso de la malla en metros


@dataclass
class Ruta:
    nombre: str
    s: np.ndarray          # distancia acumulada [m]
    elev: np.ndarray       # cota [m]
    pendiente: np.ndarray  # tanto por uno (0.05 = 5 %)
    radio: np.ndarray      # radio de curva [m], inf en recta
    vlim: np.ndarray       # límite de velocidad [m/s]
    parada: np.ndarray     # True si hay que parar en ese punto
    tramo: list[str]
    x: np.ndarray | None = None      # trazado en planta [m] (este)
    y: np.ndarray | None = None      # trazado en planta [m] (norte)
    signo: np.ndarray | None = None  # +1 curva a izquierda, -1 a derecha, 0 recta

    @property
    def longitud_km(self) -> float:
        return float(self.s[-1] / 1000)


# (nombre, longitud m, límite km/h, pendiente %, radio m (0 = recta), nº de paradas)
TRAMOS_VIGO = [
    ("Salida de casa", 300, 30, 2, 0, 1),
    ("Calle urbana", 600, 50, -3, 0, 1),
    ("Rotonda", 60, 40, 0, 20, 0),
    ("Avenida", 1200, 50, 1, 0, 2),
    ("Subida de barrio", 800, 50, 7, 0, 0),
    ("Curva en subida", 120, 50, 5, 40, 0),
    ("Bajada", 700, 50, -6, 0, 1),
    ("Acceso a la VG-20", 400, 80, 2, 150, 0),
    ("VG-20", 4000, 100, 1, 0, 0),
    ("Enlace", 600, 80, -2, 120, 0),
    ("Salida de la autovía", 300, 50, -3, 60, 1),
    ("Centro", 1500, 50, 0, 0, 4),
    ("Carretera de la costa", 2500, 70, 1, 90, 0),
    ("Llegada", 400, 30, 0, 0, 1),
]

TRAMOS_PUERTO = [
    ("Salida", 500, 50, 1, 0, 1),
    ("Subida 1", 1500, 90, 6, 80, 0),
    ("Horquilla", 80, 40, 7, 18, 0),
    ("Subida 2", 1800, 90, 6, 60, 0),
    ("Horquilla 2", 80, 40, 7, 18, 0),
    ("Alto", 800, 90, 0, 150, 0),
    ("Bajada 1", 2000, 90, -6, 70, 0),
    ("Horquilla 3", 80, 40, -7, 18, 0),
    ("Bajada 2", 1800, 90, -5, 60, 0),
    ("Llegada", 600, 50, 0, 0, 1),
]

RUTAS_SINTETICAS = {
    "Ruta tipo Vigo (sintética)": TRAMOS_VIGO,
    "Carretera de puerto (sintética)": TRAMOS_PUERTO,
}


def ruta_desde_tramos(nombre: str, tramos, ds: float = DS) -> Ruta:
    s_list, pend, radio, vlim, parada, nombres = [], [], [], [], [], []
    s0 = 0.0
    for nom, long_m, vlim_kmh, pend_pct, radio_m, n_paradas in tramos:
        n = max(1, int(round(long_m / ds)))
        idx_paradas = {round(n * k / n_paradas) - 1 for k in range(1, n_paradas + 1)} if n_paradas else set()
        for i in range(n):
            s_list.append(s0 + (i + 1) * ds)
            pend.append(pend_pct / 100)
            radio.append(radio_m if radio_m > 0 else math.inf)
            vlim.append(vlim_kmh / 3.6)
            parada.append(i in idx_paradas)
            nombres.append(nom)
        s0 += n * ds
    s = np.concatenate([[0.0], np.array(s_list)])
    pend = np.concatenate([[pend[0]], pend])
    elev = np.concatenate([[0.0], np.cumsum(np.array(pend[1:]) * ds)]) + 20.0
    radio = np.concatenate([[radio[0]], radio])
    tramo = [nombres[0]] + nombres
    x, y, signo = _trazado_sintetico(radio, tramo, ds)
    return Ruta(
        nombre=nombre,
        s=s,
        elev=elev,
        pendiente=np.array(pend),
        radio=radio,
        vlim=np.concatenate([[vlim[0]], vlim]),
        parada=np.concatenate([[True], parada]),
        tramo=tramo,
        x=x, y=y, signo=signo,
    )


def _trazado_sintetico(radio: np.ndarray, tramo: list[str], ds: float):
    """Dibuja en planta una ruta sintética: rectas y curvas enlazadas en S.

    Cada curva gira 60° (180° si es una horquilla) y la siguiente va al lado
    contrario, para que la carretera serpentee sin cerrarse sobre sí misma.
    """
    n = len(radio)
    x, y, signo = np.zeros(n), np.zeros(n), np.zeros(n)
    rumbo, lado, girado = 0.3, 1.0, 0.0
    for i in range(1, n):
        if tramo[i] != tramo[i - 1]:
            girado = 0.0
        r = radio[i]
        if not math.isinf(r):
            giro_curva = math.pi if r < 25 else math.pi / 3
            if girado >= giro_curva:
                lado, girado = -lado, 0.0
            rumbo += lado * ds / r
            girado += ds / r
            signo[i] = lado
        x[i] = x[i - 1] + ds * math.cos(rumbo)
        y[i] = y[i - 1] + ds * math.sin(rumbo)
    return x, y, signo


def ruta_sintetica(nombre: str) -> Ruta:
    return ruta_desde_tramos(nombre, RUTAS_SINTETICAS[nombre])


def _suavizar(x: np.ndarray, ventana: int) -> np.ndarray:
    if ventana <= 1 or len(x) < ventana:
        return x
    k = np.ones(ventana) / ventana
    pad = ventana // 2
    xp = np.pad(x, (pad, ventana - 1 - pad), mode="edge")
    return np.convolve(xp, k, mode="valid")


def cargar_gpx(ruta_archivo: str | Path, vlim_kmh: float = 90.0, ds: float = DS) -> Ruta:
    """Lee un GPX (por ejemplo dibujado en gpx.studio) y lo pasa a la malla."""
    arbol = ET.parse(ruta_archivo)
    puntos = []
    for el in arbol.iter():
        if el.tag.endswith("trkpt") or el.tag.endswith("rtept"):
            lat, lon = float(el.get("lat")), float(el.get("lon"))
            ele, lim = 0.0, vlim_kmh
            for hijo in el.iter():
                if hijo.tag.endswith("ele") and hijo.text:
                    ele = float(hijo.text)
                elif hijo.tag.endswith("vlim") and hijo.text:  # límite por punto (extensión propia)
                    lim = float(hijo.text)
            puntos.append((lat, lon, ele, lim))
    if len(puntos) < 2:
        raise ValueError("El GPX no tiene suficientes puntos de track")

    p = np.array(puntos)
    lat0 = math.radians(p[:, 0].mean())
    x = np.radians(p[:, 1]) * 6371000 * math.cos(lat0)
    y = np.radians(p[:, 0]) * 6371000
    d = np.hypot(np.diff(x), np.diff(y))
    keep = np.concatenate([[True], d > 0.5])
    x, y, ele, lim = x[keep], y[keep], p[keep, 2], p[keep, 3]
    s_raw = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])

    s = np.arange(0.0, s_raw[-1], ds)
    xs, ys = np.interp(s, s_raw, x), np.interp(s, s_raw, y)
    elev = _suavizar(np.interp(s, s_raw, ele), int(60 / ds))
    pend = np.clip(np.gradient(elev, ds), -0.2, 0.2)

    rumbo = np.unwrap(np.arctan2(np.gradient(ys), np.gradient(xs)))
    curv = _suavizar(np.gradient(rumbo, ds), int(30 / ds))
    with np.errstate(divide="ignore"):
        radio = np.where(np.abs(curv) > 1e-3, 1 / np.abs(curv), math.inf)
    radio = np.maximum(radio, 10.0)

    parada = np.zeros(len(s), dtype=bool)
    parada[0] = parada[-1] = True
    return Ruta(
        nombre=Path(ruta_archivo).stem,
        s=s,
        elev=elev,
        pendiente=pend,
        radio=radio,
        # Límite del punto GPX anterior (escalonado, sin mezclar 50 y 90 en 70)
        vlim=lim[np.clip(np.searchsorted(s_raw, s, side="right") - 1, 0, len(lim) - 1)] / 3.6,
        parada=parada,
        tramo=[f"Límite {int(round(v * 3.6))} km/h" for v in
               lim[np.clip(np.searchsorted(s_raw, s, side="right") - 1, 0, len(lim) - 1)] / 3.6],
        x=xs - xs[0], y=ys - ys[0],
        signo=np.where(np.isinf(radio), 0.0, np.sign(curv)),
    )
