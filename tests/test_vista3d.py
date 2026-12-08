"""Vista 3D: cada componente lleva su elemento de la maqueta y la recomendación que le toca (REQ-0050)."""
from datetime import date

from gemelo_z400 import GemeloZ400, mantenimiento
from gemelo_z400.diagnostico import evaluar
from gemelo_z400.vista3d import componentes, html_vista3d


def test_componentes_con_elemento_y_recomendacion():
    g = GemeloZ400()
    hoy = date(2026, 12, 8)
    m = mantenimiento.evaluar(g.ficha, g.estado, {}, hoy)
    recs = evaluar(m.to_dict("records"), None, None, hoy)
    comp = {c["clave"]: c for c in componentes(m, recs)}
    assert len(comp) == 11
    assert comp["neumatico_del"]["elemento"] == "Z400.RUEDAS.NEU_DEL"
    assert "6 años" in comp["neumatico_tras"]["recomendacion"]          # FM-01 con comodín NEU_*
    assert "líquido de frenos" in comp["liquido_frenos"]["recomendacion"]  # FM-04, elemento simple
    assert comp["bujias"]["recomendacion"] is None
    html = html_vista3d(m, recs, "t", "s")
    assert "__DATOS__" not in html and "Z400.RUEDAS.NEU_TRAS" in html
