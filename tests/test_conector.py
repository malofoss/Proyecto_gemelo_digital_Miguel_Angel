"""Conector: lago antes que histórico, duplicados e histórico por API (REQ-0010, REQ-0016, REQ-0018)."""
import json

from gemelo_z400.calidad import iso_utc
from servicios.conector import Conector

T0 = 1_796_700_000.0


def m(i, **kw):
    d = {"_type": "location", "lat": 42.2 + i * 1e-4, "lon": -8.77, "alt": 10, "vel": 40, "cog": 0, "acc": 5,
         "batt": 90, "tst": int(T0) + 2 * i}
    d.update(kw)
    return json.dumps(d).encode()


def test_lago_guarda_en_bruto_incluso_si_no_es_json(tmp_path):
    """REQ-0010: todo mensaje se guarda en el lago antes de procesarse, aunque no se pueda interpretar."""
    c = Conector(tmp_path)
    assert c.procesar("mqtt", "owntracks/miguel/iphone", b"esto no es json", T0) is None
    lineas = next((tmp_path / "lago").glob("*.jsonl")).read_text(encoding="utf-8").splitlines()
    assert json.loads(lineas[0])["payload"] == "esto no es json"
    assert c.hist.contar() == 0


def test_duplicados_no_se_repiten_en_el_historico(tmp_path):
    """REQ-0016: OwnTracks puede reenviar; el histórico no duplica y el lago sí conserva ambos."""
    c = Conector(tmp_path)
    c.procesar("http", "http/miguel/iphone", m(0), T0)
    n = c.hist.contar()
    c.procesar("http", "http/miguel/iphone", m(0), T0 + 1)
    assert c.hist.contar() == n
    assert len(next((tmp_path / "lago").glob("*.jsonl")).read_text().splitlines()) == 2


def test_lista_de_mensajes_http(tmp_path):
    """REQ-0002: OwnTracks HTTP puede mandar una lista de mensajes."""
    c = Conector(tmp_path)
    cuerpo = json.dumps([json.loads(m(i)) for i in range(3)]).encode()
    c.procesar("http", "http/miguel/iphone", cuerpo, T0 + 10)
    assert len(c.hist.consultar("Z400.GPS.latitud", None, None, 100)) == 3


def test_consulta_historico_por_tag_e_intervalo(tmp_path):
    """REQ-0018: consulta del histórico por tag (con comodín) e intervalo."""
    c = Conector(tmp_path)
    for i in range(5):
        c.procesar("mqtt", "uie/miguel/z400/telemetry", m(i), T0 + 2 * i)
    todas = c.hist.consultar("Z400.GPS.*", None, None, 1000)
    assert {f["t"] for f in todas} >= {"Z400.GPS.latitud", "Z400.GPS.velocidad"}
    corte = iso_utc(T0 + 4)
    lat = c.hist.consultar("Z400.GPS.latitud", corte, None, 1000)
    assert len(lat) == 3 and all(f["ts"] >= corte for f in lat)
    assert len(c.hist.ultimo()) == 8


def test_http_owntracks_exige_credenciales(tmp_path, monkeypatch):
    """REQ-0002: POST /owntracks acepta con Basic auth correcta (responde []) y rechaza sin ella (401)."""
    import base64
    import socket
    import urllib.error
    import urllib.request

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    puerto = s.getsockname()[1]
    s.close()
    monkeypatch.setenv("HTTP_PASS_MOVIL", "secreta")
    c = Conector(tmp_path)
    c.api(puerto)  # arranca la API REST en un hilo
    url = f"http://127.0.0.1:{puerto}/owntracks"
    try:
        urllib.request.urlopen(urllib.request.Request(url, m(0), {"Content-Type": "application/json"}), timeout=3)
        raise AssertionError("debía rechazarse")
    except urllib.error.HTTPError as e:
        assert e.code == 401
    cab = {"Content-Type": "application/json",
           "Authorization": "Basic " + base64.b64encode(b"movil:secreta").decode()}
    with urllib.request.urlopen(urllib.request.Request(url, m(1), cab), timeout=3) as r:
        assert json.loads(r.read()) == []
    assert c.hist.contar() == 8
