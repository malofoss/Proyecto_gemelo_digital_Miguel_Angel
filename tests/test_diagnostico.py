"""Diagnóstico FMECA y orden de las recomendaciones (REQ-0041, REQ-0043, REQ-0034)."""
from datetime import date, timedelta

from gemelo_z400 import GemeloZ400, mantenimiento
from gemelo_z400.diagnostico import FMECA, evaluar, npr

HOY = date(2026, 12, 8)


def mant():
    g = GemeloZ400()
    return mantenimiento.evaluar(g.ficha, g.estado, {}, HOY).to_dict("records")


def test_orden_por_nivel_y_urgencia():
    """REQ-0043: primero lo que hay que cambiar ya; dentro de "atención", lo que vence en menos de 30 días."""
    act = evaluar(mant(), None, None, HOY)
    assert act[0]["fmeca"] == "FM-04" and act[0]["nivel"] == "cambiar"      # líquido de frenos vencido
    assert act[1]["fmeca"] == "FM-01" and act[1]["dias_restantes"] == 7      # neumáticos de 6 años


def test_componente_sin_registro_activa_fm10():
    """FM-10: si falta la fecha del último cambio, se recomienda preguntar al taller."""
    m = mant()
    for x in m:
        if x["clave"] == "refrigerante":
            x["nivel"] = "sin datos"
    assert "FM-10" in {a["fmeca"] for a in evaluar(m, None, None, HOY)}


def test_cada_recomendacion_explica_su_base():
    """REQ-0041: cada recomendación dice en qué datos se basa y a qué modo de fallo responde."""
    for a in evaluar(mant(), None, {"muestras_total": 100, "muestras_descartadas": 30, "bateria_min": 12}, HOY):
        assert a["basado_en"] and a["fmeca"] and a["elemento"]


def test_consumo_anomalo_activa_fm07():
    val = {"intervalos": [{"anomalo": True, "error_rel_litros": 0.22, "hasta": HOY,
                           "km_l_real": 17.0, "km_l_previsto": 20.8}]}
    assert any(a["fmeca"] == "FM-07" for a in evaluar(mant(), val, None, HOY))


def test_tabla_fmeca_completa():
    assert len({f["id"] for f in FMECA}) == len(FMECA)
    assert all(1 <= f[c] <= 10 for f in FMECA for c in "SOD") and max(npr(f) for f in FMECA) <= 1000
