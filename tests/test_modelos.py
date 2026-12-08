"""Modelos de comportamiento: calibración, dinámica sobre perfil medido y desgaste (REQ-0030, REQ-0023, REQ-0033)."""
import numpy as np
import pytest

from gemelo_z400 import GemeloZ400, cargar_gpx, ruta_sintetica
from gemelo_z400.dinamica import consumo_perfil, resumen
from gemelo_z400.escenarios import ESCENARIO_REFERENCIA, crear_escenario
from gemelo_z400.gemelo import DATOS


@pytest.fixture(scope="module")
def g():
    return GemeloZ400()


def test_calibracion_reproduce_el_consumo_del_cuadro(g):
    """REQ-0030: la ruta de referencia calibrada da el consumo medio real (20,8 km/L) con ±0,1 km/L."""
    r = resumen(g.simular(ruta_sintetica("Ruta tipo Vigo (sintética)"), ESCENARIO_REFERENCIA))
    assert r["km_l"] == pytest.approx(g.estado["ultima_lectura"]["consumo_medio_km_l"], abs=0.1)


def test_modelo_sobre_perfil_medido_coincide_con_la_simulacion(g):
    """REQ-0023: aplicado al perfil exacto de la simulación, el modelo de perfil da los mismos litros (±3 %)."""
    ruta = cargar_gpx(DATOS / "rutas" / "Samil - Oia (costa).gpx")
    df = g.simular(ruta, ESCENARIO_REFERENCIA)
    t = np.concatenate([[0.0], df["tiempo_s"].to_numpy()])
    v = np.concatenate([[0.0], df["velocidad_kmh"].to_numpy() / 3.6])
    pend = np.concatenate([[0.0], df["pendiente_pct"].to_numpy() / 100])
    c = consumo_perfil(g.moto, t, v, pend, g.moto.masa_kg + g.masa_piloto, g.factor_consumo)
    assert c["litros"] == pytest.approx(df["litros_acum"].iloc[-1], rel=0.03)


def test_estilo_agresivo_gasta_y_desgasta_mas(g):
    """REQ-0033 (coherencia física): el estilo agresivo consume más y desgasta más frenos y neumáticos."""
    ruta = ruta_sintetica("Ruta tipo Vigo (sintética)")
    norm, agr = (resumen(g.simular(ruta, crear_escenario(e))) for e in ("normal", "agresivo"))
    assert agr["l_100km"] > norm["l_100km"]
    f = g.factores_uso(agr, crear_escenario("agresivo"))
    assert f["frenos"] > 1 and f["neumatico"] > 1
