"""Calibración y validación del modelo de consumo con los repostajes reales.

Datos: ``datos/repostajes.csv`` (fecha, odometro_km, litros, lleno, nota), que el
propietario rellena desde el dashboard. Entre dos repostajes con el depósito
lleno se conoce el consumo real: km del odómetro / litros repostados.

Para cada intervalo, el modelo predice los litros a partir de los viajes GPS de
ese periodo (perfil medido): litros_modelo × km_odómetro / km_GPS × factor.
Si el GPS cubre menos del 60 % de los km, el intervalo no sirve para validar.

- Calibración: la primera mitad de los intervalos (orden cronológico) fija el
  factor = Σ litros reales / Σ litros del modelo sin calibrar.
- Validación: la segunda mitad, que el ajuste no ha visto. Métricas: MAE en km/L
  y error relativo medio (MAPE) en litros.

También valida la dinámica con el tiempo de los viajes que coinciden con una ruta
conocida: MAE en minutos entre el tiempo real y el simulado.
"""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

COBERTURA_MIN = 0.6
UMBRAL_ANOMALIA = 0.15  # consumo real un 15 % por encima de lo previsto


def leer_repostajes(ruta: Path) -> pd.DataFrame:
    if not ruta.exists():
        return pd.DataFrame(columns=["fecha", "odometro_km", "litros", "lleno", "nota"])
    df = pd.read_csv(ruta)
    if df.empty:
        return df
    df["fecha"] = pd.to_datetime(df["fecha"]).dt.date
    df["lleno"] = df["lleno"].astype(str).str.lower().isin(["1", "true", "si", "sí", "s"])
    return df.sort_values(["fecha", "odometro_km"]).reset_index(drop=True)


def intervalos(rep: pd.DataFrame) -> list[dict]:
    """Intervalos entre llenos consecutivos con los litros repostados en medio."""
    salida, previo, litros = [], None, 0.0
    for _, r in rep.iterrows():
        if previo is not None:
            litros += float(r["litros"])
        if r["lleno"]:
            if previo is not None and r["odometro_km"] > previo["odometro_km"] and litros > 0:
                km = float(r["odometro_km"] - previo["odometro_km"])
                salida.append({"desde": previo["fecha"], "hasta": r["fecha"], "km": km,
                               "litros_reales": litros, "km_l_real": km / litros})
            previo, litros = r, 0.0
    return salida


def _viajes_en(viajes: list[dict], desde, hasta) -> list[dict]:
    from datetime import datetime, timezone
    def dia(t):
        return datetime.fromtimestamp(t, tz=timezone.utc).date()
    return [v for v in viajes if desde < dia(v["inicio"]) <= hasta]


def validar(rep: pd.DataFrame, viajes: list[dict], factor_inicial: float) -> dict:
    ints = intervalos(rep)
    for it in ints:
        vs = _viajes_en(viajes, it["desde"], it["hasta"])
        km_gps = sum(v["km"] for v in vs)
        l_f1 = sum(v["litros_modelo_f1"] for v in vs)
        it["km_gps"] = round(km_gps, 1)
        it["cobertura"] = round(km_gps / it["km"], 2) if it["km"] else 0.0
        it["litros_modelo_f1"] = l_f1 * it["km"] / km_gps if km_gps > 0 else None
        it["util"] = it["cobertura"] >= COBERTURA_MIN and l_f1 > 0

    utiles = [i for i in ints if i["util"]]
    n_cal = math.ceil(len(utiles) / 2) if len(utiles) >= 2 else len(utiles)
    cal, val = utiles[:n_cal], utiles[n_cal:]
    if cal:
        factor = sum(i["litros_reales"] for i in cal) / sum(i["litros_modelo_f1"] for i in cal)
        fuente = f"calibrado con {len(cal)} intervalo(s) de repostaje"
    else:
        factor = factor_inicial
        fuente = "consumo medio del cuadro (sin repostajes con GPS todavía)"

    for i in ints:
        i["conjunto"] = "calibración" if i in cal else "validación" if i in val else "sin GPS suficiente"
        if i["litros_modelo_f1"]:
            i["litros_previstos"] = i["litros_modelo_f1"] * factor
            i["km_l_previsto"] = i["km"] / i["litros_previstos"]
            i["error_km_l"] = i["km_l_previsto"] - i["km_l_real"]
            i["error_rel_litros"] = (i["litros_reales"] - i["litros_previstos"]) / i["litros_previstos"]
            i["anomalo"] = i["error_rel_litros"] > UMBRAL_ANOMALIA

    metricas = None
    if val:
        metricas = {
            "n_validacion": len(val),
            "mae_km_l": sum(abs(i["error_km_l"]) for i in val) / len(val),
            "mape_litros_pct": 100 * sum(abs(i["error_rel_litros"]) for i in val) / len(val),
        }
    estado = ("validado" if metricas else
              "calibrado, falta un intervalo para validar" if cal else
              "pendiente de datos: hacen falta al menos 3 repostajes con el depósito lleno y viajes GPS entre ellos")
    return {"factor": factor, "fuente_factor": fuente, "intervalos": ints, "metricas": metricas, "estado": estado}


def validar_tiempos(viajes: list[dict]) -> dict:
    """Error del tiempo de ruta: real (GPS) frente al simulado, en viajes por rutas conocidas."""
    filas = [{"ruta": v["ruta_conocida"], "real_min": v["duracion_min"], "simulado_min": v["tiempo_simulado_min"],
              "error_min": v["duracion_min"] - v["tiempo_simulado_min"]}
             for v in viajes if v.get("ruta_conocida") and v.get("tiempo_simulado_min")]
    mae = sum(abs(f["error_min"]) for f in filas) / len(filas) if filas else None
    return {"viajes": filas, "mae_min": mae}
