"""Registros desde el dashboard: no pisan cambios hechos en el fichero después de abrir la sesión (REQ-0051)."""
import json
import shutil
from datetime import date

from gemelo_z400 import GemeloZ400
from gemelo_z400.gemelo import DATOS


def test_registrar_mantenimiento_conserva_cambios_externos(tmp_path):
    for f in ("ficha_tecnica.json", "estado_moto.json", "historial.csv"):
        shutil.copy(DATOS / f, tmp_path / f)
    g = GemeloZ400(tmp_path)  # sesión abierta con el estado de ese momento
    est = json.loads((tmp_path / "estado_moto.json").read_text(encoding="utf-8"))
    est["componentes"]["bujias"]["nota"] = "cambio hecho fuera de esta sesión"
    (tmp_path / "estado_moto.json").write_text(json.dumps(est, ensure_ascii=False), encoding="utf-8")

    g.registrar_mantenimiento(date(2026, 12, 8), 9559, ["neumatico_tras"], "prueba")

    final = json.loads((tmp_path / "estado_moto.json").read_text(encoding="utf-8"))
    assert final["componentes"]["bujias"]["nota"] == "cambio hecho fuera de esta sesión"
    assert final["componentes"]["neumatico_tras"]["fecha"] == "2026-12-08"
    assert (tmp_path / "historial.csv").read_text(encoding="utf-8").strip().endswith("Neumático trasero. prueba")
