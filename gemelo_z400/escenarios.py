"""Escenarios "¿qué pasa si…?": estilo de conducción, clima y carga."""
from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Escenario:
    estilo: str = "normal"
    clima: str = "seco"
    carga: str = "solo"
    # Parámetros del conductor
    acel_max: float = 2.0          # m/s² que pide el piloto
    fren_max: float = 3.5          # m/s² de deceleración habitual
    factor_vel: float = 1.0        # velocidad respecto al límite
    rpm_cambio: float = 5500       # rpm a las que sube de marcha
    inclinacion_max_deg: float = 32
    # Entorno y moto
    mu: float = 0.95               # adherencia neumático-asfalto
    factor_crr: float = 1.0
    masa_extra_kg: float = 0.0
    factor_cadena: float = 1.0     # suciedad y agua aceleran el desgaste
    espera_parada_s: float = 20.0  # tiempo medio parado en semáforos

    @property
    def nombre(self) -> str:
        return f"{self.estilo} · {self.clima} · {self.carga}"


ESTILOS = {
    "tranquilo": dict(acel_max=1.3, fren_max=2.5, factor_vel=0.92, rpm_cambio=4000, inclinacion_max_deg=25),
    "normal": dict(acel_max=2.0, fren_max=3.5, factor_vel=1.0, rpm_cambio=5500, inclinacion_max_deg=32),
    "agresivo": dict(acel_max=3.5, fren_max=6.0, factor_vel=1.12, rpm_cambio=9000, inclinacion_max_deg=42),
}

CARGAS = {
    "solo": dict(masa_extra_kg=0.0),
    "con pasajero": dict(masa_extra_kg=70.0),
}


def crear_escenario(estilo: str = "normal", clima: str = "seco", carga: str = "solo") -> Escenario:
    esc = Escenario(estilo=estilo, clima=clima, carga=carga, **ESTILOS[estilo], **CARGAS[carga])
    if clima == "lluvia":
        # Menos agarre: el piloto inclina menos, frena antes y va algo más despacio.
        esc = replace(
            esc,
            mu=0.55,
            factor_crr=1.15,
            inclinacion_max_deg=min(esc.inclinacion_max_deg, 25),
            fren_max=min(esc.fren_max, 0.55 * 9.81 * 0.75),
            acel_max=min(esc.acel_max, 2.2),
            factor_vel=esc.factor_vel * 0.9,
            factor_cadena=1.6,
        )
    return esc


ESCENARIO_REFERENCIA = crear_escenario()
