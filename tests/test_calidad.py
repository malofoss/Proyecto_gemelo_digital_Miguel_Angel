"""Calidad del dato en el conector: V/Q/K y marca temporal (REQ-0011 a REQ-0015)."""
from gemelo_z400.calidad import Normalizador, epoca, iso_utc

T0 = 1_796_700_000.0


def msg(**kw):
    base = {"_type": "location", "lat": 42.2, "lon": -8.77, "alt": 20, "vel": 50, "cog": 90, "acc": 6, "batt": 80,
            "tst": int(T0)}
    base.update(kw)
    return base


def tags(muestra):
    return {x["t"]: x for x in muestra["tags"]}


def test_marca_temporal_utc_y_campos_vqk():
    """REQ-0011: cada valor lleva V, Q, K y marca temporal UTC ISO 8601."""
    m = Normalizador().normalizar(msg(), "f", T0 + 1)
    assert m["ts"] == iso_utc(T0) and m["ts"].endswith("Z")
    assert abs(epoca(m["ts"]) - T0) < 1e-3
    assert all({"t", "v", "q", "k"} <= set(x) for x in m["tags"])
    assert all(x["k"] == 0 and x["q"] == 0 for x in m["tags"])


def test_q1_si_llega_diferido():
    """REQ-0012: Q=1 cuando el dato llega con más de 120 s de retraso."""
    t = tags(Normalizador().normalizar(msg(), "f", T0 + 121))
    assert t["Z400.GPS.velocidad"]["q"] == 1
    assert t["Z400.ENLACE.retraso"]["k"] == 0  # el retraso no es un fallo de coherencia


def test_fuera_de_rango_con_margen():
    """REQ-0013: K=30/40 fuera de rango con un 10 % de margen."""
    n = Normalizador()
    assert tags(n.normalizar(msg(vel=205), "f", T0))["Z400.GPS.velocidad"]["k"] == 0      # dentro del margen
    assert tags(n.normalizar(msg(vel=412, tst=T0 + 5), "f", T0 + 5))["Z400.GPS.velocidad"]["k"] == 30
    assert tags(n.normalizar(msg(alt=-900, tst=T0 + 9), "f", T0 + 9))["Z400.GPS.altitud"]["k"] == 40


def test_campo_ausente_no_inicializado():
    m = msg()
    del m["batt"]
    assert tags(Normalizador().normalizar(m, "f", T0))["Z400.MOVIL.bateria"]["k"] == 1


def test_precision_mala_invalida_la_posicion():
    """REQ-0014: precisión peor que 50 m → K=20 en latitud y longitud."""
    t = tags(Normalizador().normalizar(msg(acc=80), "f", T0))
    assert t["Z400.GPS.latitud"]["k"] == 20 and t["Z400.GPS.longitud"]["k"] == 20


def test_salto_imposible_y_futuro():
    """REQ-0015: K=50 si el salto implica más de 250 km/h o la marca temporal viene del futuro."""
    n = Normalizador()
    n.normalizar(msg(), "f", T0)
    t = tags(n.normalizar(msg(lat=42.25, tst=T0 + 10), "f", T0 + 10))   # 5,5 km en 10 s
    assert t["Z400.GPS.latitud"]["k"] == 50
    t = tags(n.normalizar(msg(lat=42.2003, tst=T0 + 12), "f", T0 + 12))  # 33 m en 12 s desde el último bueno
    assert t["Z400.GPS.latitud"]["k"] == 0
    t = tags(n.normalizar(msg(tst=T0 + 3600), "f", T0))
    assert all(x["k"] == 50 for x in t.values())


def test_otros_tipos_de_mensaje_se_ignoran():
    assert Normalizador().normalizar({"_type": "transition"}, "f", T0) is None
