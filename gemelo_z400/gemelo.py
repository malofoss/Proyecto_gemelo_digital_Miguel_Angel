"""El gemelo digital: une la ficha técnica, el estado real de la moto y los modelos."""
from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path

import pandas as pd

from . import mantenimiento
from .dinamica import Moto, resumen, simular
from .escenarios import ESCENARIO_REFERENCIA, Escenario
from .ruta import Ruta, ruta_sintetica

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
RUTA_REFERENCIA = "Ruta tipo Vigo (sintética)"


def _leer_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


class GemeloZ400:
    def __init__(self, carpeta_datos: Path = DATOS):
        self.carpeta = Path(carpeta_datos)
        self.ficha = _leer_json(self.carpeta / "ficha_tecnica.json")
        self.estado = _leer_json(self.carpeta / "estado_moto.json")
        self.moto = Moto.desde_ficha(self.ficha)
        self.masa_piloto = self.ficha["piloto"]["masa_kg"]
        self.factor_consumo = self._calibrar()

    # ---------- Calibración ----------
    def _calibrar(self) -> float:
        """Factor que hace que la ruta de referencia dé el consumo medio real.

        El combustible es proporcional al factor, así que basta una simulación.
        """
        real_km_l = self.estado["ultima_lectura"]["consumo_medio_km_l"]
        base = resumen(simular(ruta_sintetica(RUTA_REFERENCIA), self.moto, ESCENARIO_REFERENCIA,
                               self.masa_piloto, 1.0))
        return base["km_l"] / real_km_l

    # ---------- Simulación ----------
    def simular(self, ruta: Ruta, esc: Escenario) -> pd.DataFrame:
        return simular(ruta, self.moto, esc, self.masa_piloto, self.factor_consumo)

    def referencia(self) -> dict:
        if getattr(self, "_ref", None) is None:
            self._ref = resumen(self.simular(ruta_sintetica(RUTA_REFERENCIA), ESCENARIO_REFERENCIA))
        return self._ref

    def factores_uso(self, res: dict, esc: Escenario) -> dict[str, float]:
        ref = self.referencia()
        return {
            "neumatico": res["neumatico_kj_km"] / ref["neumatico_kj_km"],
            "frenos": res["freno_kj_km"] / ref["freno_kj_km"],
            "cadena": res["traccion_kj_km"] / ref["traccion_kj_km"] * esc.factor_cadena,
        }

    # ---------- Estado y mantenimiento ----------
    def hoy(self) -> date:
        return date.today()

    def edad_anios(self) -> float:
        return (self.hoy() - date.fromisoformat(self.estado["matricula_fecha"])).days / 365.25

    def mantenimiento(self, factores: dict[str, float] | None = None,
                      km_anuales: float | None = None) -> pd.DataFrame:
        return mantenimiento.evaluar(self.ficha, self.estado, factores or {}, self.hoy(), km_anuales)

    # ---------- Sincronización con la moto real ----------
    def guardar(self) -> None:
        (self.carpeta / "estado_moto.json").write_text(
            json.dumps(self.estado, ensure_ascii=False, indent=2), encoding="utf-8")

    def _historial(self, fecha: str, tipo: str, km: int, detalle: str) -> None:
        with open(self.carpeta / "historial.csv", "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([fecha, tipo, km, detalle])

    def releer(self) -> None:
        """Vuelve a leer el estado del disco. Se llama antes de cada registro para no pisar
        cambios hechos por otra sesión del dashboard o a mano en el fichero."""
        self.estado = _leer_json(self.carpeta / "estado_moto.json")

    def registrar_lectura(self, fecha: date, odometro_km: int, consumo_km_l: float) -> None:
        self.releer()
        anterior = self.estado["ultima_lectura"]["odometro_km"]
        if odometro_km < anterior:
            raise ValueError(f"El odómetro no puede bajar (último: {anterior} km)")
        self.estado["ultima_lectura"] = {
            "fecha": fecha.isoformat(), "odometro_km": int(odometro_km),
            "consumo_medio_km_l": float(consumo_km_l), "fuente": "Dashboard",
        }
        edad = (fecha - date.fromisoformat(self.estado["matricula_fecha"])).days / 365.25
        self.estado["uso"]["km_anuales"] = round(odometro_km / max(edad, 0.1))
        self.guardar()
        self._historial(fecha.isoformat(), "lectura", odometro_km,
                        f"ODO {odometro_km} km, consumo medio {consumo_km_l} km/L")
        self.factor_consumo = self._calibrar()
        self._ref = None

    def registrar_mantenimiento(self, fecha: date, odometro_km: int, claves: list[str], nota: str = "") -> None:
        self.releer()
        for c in claves:
            self.estado["componentes"][c] = {"fecha": fecha.isoformat(), "km": int(odometro_km),
                                             "supuesto": False, "nota": nota or "Registrado desde el dashboard"}
        if odometro_km > self.estado["ultima_lectura"]["odometro_km"]:
            self.estado["ultima_lectura"]["odometro_km"] = int(odometro_km)
            self.estado["ultima_lectura"]["fecha"] = fecha.isoformat()
        self.guardar()
        nombres = ", ".join(self.ficha["mantenimiento"][c]["nombre"] for c in claves)
        self._historial(fecha.isoformat(), "mantenimiento", odometro_km, f"{nombres}. {nota}".strip())

    def historial(self) -> pd.DataFrame:
        return pd.read_csv(self.carpeta / "historial.csv")
