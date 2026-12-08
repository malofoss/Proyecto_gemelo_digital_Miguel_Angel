"""Calibración y validación con repostajes; consumo anómalo (REQ-0031, REQ-0034)."""
from datetime import date, datetime, timezone

import pandas as pd
import pytest

from gemelo_z400.validacion import intervalos, validar, validar_tiempos


def viaje(dia, km, litros_f1):
    t = datetime(2027, 6, dia, 10, tzinfo=timezone.utc).timestamp()
    return {"inicio": t, "fin": t + 3600, "km": km, "litros_modelo_f1": litros_f1}


def rep(filas):
    df = pd.DataFrame(filas, columns=["fecha", "odometro_km", "litros", "lleno", "nota"])
    df["fecha"] = pd.to_datetime(df["fecha"]).dt.date
    return df


def test_intervalos_entre_llenos_suman_repostajes_parciales():
    r = rep([("2027-06-01", 10000, 12, True, ""), ("2027-06-05", 10100, 3, False, ""),
             ("2027-06-10", 10250, 9, True, "")])
    it = intervalos(r)
    assert len(it) == 1 and it[0]["km"] == 250 and it[0]["litros_reales"] == 12


def test_calibra_con_la_primera_mitad_y_valida_con_la_segunda():
    """REQ-0031: el factor sale de intervalos de calibración y el error se mide en otros distintos."""
    r = rep([("2027-06-01", 10000, 12, True, ""), ("2027-06-10", 10250, 12.5, True, ""),
             ("2027-06-20", 10500, 12.0, True, ""), ("2027-06-28", 10750, 13.0, True, "")])
    # el modelo sin calibrar predice 10 L cada 250 km; con 3 intervalos, 2 calibran y 1 valida
    vs = [viaje(5, 250, 10.0), viaje(15, 250, 10.0), viaje(25, 250, 10.0)]
    res = validar(r, vs, factor_inicial=1.0)
    conj = [i["conjunto"] for i in res["intervalos"]]
    assert conj == ["calibración", "calibración", "validación"]
    assert res["factor"] == pytest.approx((12.5 + 12.0) / 20.0)
    assert res["metricas"]["n_validacion"] == 1
    assert res["metricas"]["mape_litros_pct"] == pytest.approx(100 * (13.0 - 12.25) / 12.25, rel=1e-6)


def test_sin_gps_suficiente_usa_el_factor_inicial():
    r = rep([("2027-06-01", 10000, 12, True, ""), ("2027-06-10", 10250, 12.5, True, "")])
    res = validar(r, [viaje(5, 50, 2.0)], factor_inicial=1.256)
    assert res["factor"] == 1.256 and res["metricas"] is None
    assert res["intervalos"][0]["conjunto"] == "sin GPS suficiente"


def test_consumo_anomalo():
    """REQ-0034: consumo real más de un 15 % por encima de lo previsto → intervalo anómalo."""
    r = rep([("2027-06-01", 10000, 12, True, ""), ("2027-06-10", 10250, 12.0, True, ""),
             ("2027-06-20", 10500, 15.0, True, "")])
    res = validar(r, [viaje(5, 250, 10.0), viaje(15, 250, 10.0)], factor_inicial=1.0)
    assert res["intervalos"][-1]["anomalo"] is True


def test_validacion_de_tiempos():
    """REQ-0032: MAE del tiempo de ruta frente al simulado."""
    vs = [{"ruta_conocida": "R", "duracion_min": 42.0, "tiempo_simulado_min": 40.0},
          {"ruta_conocida": "R", "duracion_min": 39.0, "tiempo_simulado_min": 40.0},
          {"ruta_conocida": None, "duracion_min": 10.0, "tiempo_simulado_min": None}]
    assert validar_tiempos(vs)["mae_min"] == pytest.approx(1.5)
