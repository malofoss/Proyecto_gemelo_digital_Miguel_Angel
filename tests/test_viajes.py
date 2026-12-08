"""Viajes a partir de telemetría simulada (REQ-0020 a REQ-0022, REQ-0032)."""
import time

import pytest

from gemelo_z400 import GemeloZ400
from gemelo_z400.calidad import Normalizador
from gemelo_z400.gemelo import DATOS
from gemelo_z400.viajes import analizar, puntos_desde_muestras, segmentar
from servicios.simulador import RUTA_DEFECTO, generar_mensajes


@pytest.fixture(scope="module")
def muestras():
    t0 = time.time() - 7200
    msgs = generar_mensajes(RUTA_DEFECTO, "normal", "seco", "solo", 2.0, t0, True, 0.0, None)
    n = Normalizador()
    return [n.normalizar(m, "sim", m["tst"] + 1) for m in msgs]


def test_anomalias_se_descartan(muestras):
    """Las posiciones con K≠0 (salto, mala precisión) no entran en el viaje."""
    puntos, cal = puntos_desde_muestras(muestras)
    assert cal["descartadas"] == 2 and len(puntos) == cal["muestras"] - 2


def test_segmentacion_por_hueco(muestras):
    """REQ-0020: más de 10 min sin posiciones abre un viaje nuevo."""
    puntos, _ = puntos_desde_muestras(muestras)
    assert len(segmentar(puntos)) == 1
    mitad = len(puntos) // 2
    for p in puntos[mitad:]:
        p.t += 1200
    assert len(segmentar(puntos)) == 2


def test_km_y_tiempo_del_viaje(muestras):
    """REQ-0022 y REQ-0032: km con menos de un 2 % de error y ruta conocida reconocida y simulada."""
    g = GemeloZ400()
    puntos, _ = puntos_desde_muestras(muestras)
    r = analizar(puntos, g, g.factor_consumo, DATOS / "rutas")
    assert r["km"] == pytest.approx(35.6, rel=0.02)
    assert r["ruta_conocida"] == "Samil - Oia (costa)"
    assert abs(r["duracion_min"] - r["tiempo_simulado_min"]) / r["tiempo_simulado_min"] < 0.10
    assert 15 < r["km_l_estimado"] < 40


@pytest.mark.parametrize("estilo", ["tranquilo", "normal", "agresivo"])
def test_rango_validado_del_modelo_sobre_perfil_gps(estilo):
    """REQ-0023 y ficha MOD-001: con GPS a ≤ 2 s, los litros quedan a menos de un 8 % de la simulación
    y la distancia a menos de un 2 %, también con estilo agresivo (cambio de marcha estimado)."""
    from gemelo_z400 import cargar_gpx
    from gemelo_z400.dinamica import resumen
    from gemelo_z400.escenarios import crear_escenario

    g = GemeloZ400()
    sim = resumen(g.simular(cargar_gpx(RUTA_DEFECTO), crear_escenario(estilo)))
    msgs = generar_mensajes(RUTA_DEFECTO, estilo, "seco", "solo", 2.0, time.time() - 7200, False, 0.0, None)
    n = Normalizador()
    puntos, _ = puntos_desde_muestras([n.normalizar(m, "s", m["tst"] + 1) for m in msgs])
    r = analizar(puntos, g, g.factor_consumo)
    assert abs(r["litros_estimados"] / sim["litros"] - 1) < 0.08
    assert abs(r["km"] / sim["distancia_km"] - 1) < 0.02


def test_origen_simulado_o_real():
    """Los datos del simulador no se confunden con los de la moto (REQ-0024, REQ-0033)."""
    from gemelo_z400.viajes import es_simulado
    assert es_simulado("uie/miguel/z400/telemetry") and es_simulado("http/miguel/simulador")
    assert not es_simulado("owntracks/miguel/iphone") and not es_simulado("http/miguel/iphone")
