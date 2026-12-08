"""Modelo físico longitudinal de la Z400.

Para una ruta y un escenario genera la telemetría que daría la moto real:
velocidad, aceleraciones, inclinación, marcha, rpm, potencia y consumo.

Modelo:
- Fuerzas: aerodinámica, rodadura, pendiente e inercia (con masas rotativas).
- Perfil de velocidad: límites de la vía y de curva (inclinación máxima),
  pasada hacia atrás para las frenadas y hacia delante para las aceleraciones
  (limitadas por el piloto, el motor y la adherencia).
- Consumo: modelo de líneas de Willans, P_comb = (P_motor + P_rozamiento) / η_ind,
  con el rozamiento de Heywood. Corte de inyección al retener.
  Un factor de calibración ajusta el resultado al consumo medio real de la moto.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .escenarios import Escenario
from .ruta import Ruta

G = 9.81


@dataclass
class Moto:
    masa_kg: float
    CdA: float
    Crr: float
    rho_aire: float
    r_rueda: float
    primaria: float
    final: float
    marchas: list[float]
    eta_trans: float
    rpm_curva: np.ndarray
    par_curva: np.ndarray
    rpm_ralenti: float
    rpm_corte: float
    cilindrada_m3: float
    eta_ind: float
    dens_gasolina: float
    pci_j_kg: float
    reparto_freno_del: float

    @classmethod
    def desde_ficha(cls, ficha: dict) -> "Moto":
        m, t, c = ficha["motor"], ficha["transmision"], ficha["chasis"]
        a, con = ficha["aerodinamica_y_rodadura"], ficha["consumo"]
        return cls(
            masa_kg=c["masa_orden_marcha_kg"],
            CdA=a["CdA_m2"],
            Crr=a["Crr"],
            rho_aire=a["densidad_aire"],
            r_rueda=c["radio_rueda_trasera_m"],
            primaria=t["primaria"],
            final=t["final"],
            marchas=list(t["marchas"]),
            eta_trans=t["rendimiento"],
            rpm_curva=np.array(m["curva_par"]["rpm"], dtype=float),
            par_curva=np.array(m["curva_par"]["par_nm"], dtype=float),
            rpm_ralenti=m["rpm_ralenti"],
            rpm_corte=m["rpm_corte"],
            cilindrada_m3=m["cilindrada_cc"] * 1e-6,
            eta_ind=con["rendimiento_indicado"],
            dens_gasolina=con["densidad_gasolina_kg_l"],
            pci_j_kg=con["pci_gasolina_mj_kg"] * 1e6,
            reparto_freno_del=c["reparto_frenada_delantero"],
        )

    def relacion_total(self, marcha: int) -> float:
        return self.primaria * self.marchas[marcha - 1] * self.final

    def rpm(self, v: float, marcha: int) -> float:
        return v / self.r_rueda * 60 / (2 * math.pi) * self.relacion_total(marcha)

    def par(self, rpm: float) -> float:
        return float(np.interp(rpm, self.rpm_curva, self.par_curva))

    def fuerza_max_rueda(self, v: float, marcha: int) -> float:
        rpm = max(self.rpm(v, marcha), self.rpm_ralenti)
        if rpm > self.rpm_corte:
            return 0.0
        return self.par(rpm) * self.relacion_total(marcha) * self.eta_trans / self.r_rueda

    def mejor_fuerza(self, v: float) -> float:
        return max(self.fuerza_max_rueda(v, g) for g in range(1, len(self.marchas) + 1))

    def potencia_rozamiento(self, rpm: float) -> float:
        """Pérdidas internas del motor (Heywood): fmep [kPa] = 97 + 15 N + 5 N², N en krpm."""
        n = rpm / 1000
        fmep = (97 + 15 * n + 5 * n * n) * 1e3
        return fmep * self.cilindrada_m3 * rpm / 120


def _resistencias(moto: Moto, masa: float, esc: Escenario, v: float, pend: float) -> float:
    aero = 0.5 * moto.rho_aire * moto.CdA * v * v
    rod = moto.Crr * esc.factor_crr * masa * G * math.cos(math.atan(pend))
    grav = masa * G * math.sin(math.atan(pend))
    return aero + rod + grav


def _elegir_marcha(moto: Moto, v: float, f_necesaria: float, rpm_cambio: float) -> int:
    n = len(moto.marchas)
    # Marcha más larga que mantiene el motor por encima de un mínimo razonable
    rpm_min = max(2500.0, rpm_cambio * 0.55)
    marcha = 1
    for g in range(n, 0, -1):
        if moto.rpm(v, g) >= rpm_min:
            marcha = g
            break
    # Si se pide más fuerza de la que da esa marcha, reduce
    while marcha > 1 and f_necesaria > 0.9 * moto.fuerza_max_rueda(v, marcha) \
            and moto.rpm(v, marcha - 1) < moto.rpm_corte * 0.95:
        marcha -= 1
    # No pasar del corte
    while marcha < n and moto.rpm(v, marcha) > moto.rpm_corte * 0.97:
        marcha += 1
    return marcha


def simular(ruta: Ruta, moto: Moto, esc: Escenario, masa_piloto: float = 75.0,
            factor_consumo: float = 1.0) -> pd.DataFrame:
    """Simula la ruta y devuelve la telemetría punto a punto."""
    masa = moto.masa_kg + masa_piloto + esc.masa_extra_kg
    n = len(ruta.s)
    ds = np.diff(ruta.s)

    # 1) Velocidad máxima en cada punto: límite de la vía y de la curva
    tan_lean = math.tan(math.radians(esc.inclinacion_max_deg))
    mu_lat = min(tan_lean, 0.9 * esc.mu)
    v_curva = np.sqrt(mu_lat * G * np.where(np.isinf(ruta.radio), 1e9, ruta.radio))
    v = np.minimum(ruta.vlim * esc.factor_vel, v_curva)
    v[ruta.parada] = 0.0

    # 2) Pasada hacia atrás: frenar a tiempo
    a_fren = min(esc.fren_max, 0.85 * esc.mu * G)
    for i in range(n - 2, -1, -1):
        v[i] = min(v[i], math.sqrt(v[i + 1] ** 2 + 2 * a_fren * ds[i]))

    # 3) Pasada hacia delante: acelerar lo que permiten piloto, motor y agarre
    m_rot = 1.05  # equivalente de masas rotativas
    for i in range(n - 1):
        vi = v[i]
        f_motor = moto.mejor_fuerza(max(vi, 0.5))
        a_motor = (f_motor - _resistencias(moto, masa, esc, vi, ruta.pendiente[i])) / (masa * m_rot)
        a_agarre = 0.6 * esc.mu * G  # carga sobre la rueda trasera
        a = max(min(esc.acel_max, a_motor, a_agarre), -2.0)
        v_sig = math.sqrt(max(vi * vi + 2 * a * ds[i], 0.0))
        v[i + 1] = min(v[i + 1], v_sig)

    # 4) Variables por tramo entre puntos
    filas = []
    t = 0.0
    comb_l = 0.0
    e_freno = 0.0
    trabajo_traccion = 0.0
    trabajo_neumatico = 0.0
    for i in range(n - 1):
        v0, v1 = v[i], v[i + 1]
        vm = max(0.5 * (v0 + v1), 0.3)
        dt = ds[i] / vm
        acc = (v1 * v1 - v0 * v0) / (2 * ds[i])
        pend = ruta.pendiente[i]
        f_res = _resistencias(moto, masa, esc, vm, pend)
        f_rueda = masa * m_rot * acc + f_res

        marcha = _elegir_marcha(moto, vm, f_rueda, esc.rpm_cambio)
        rpm = max(moto.rpm(vm, marcha), moto.rpm_ralenti)
        if vm < 1.5:
            rpm = max(rpm, 1800.0)  # arrancando con embrague

        p_rueda = f_rueda * vm
        if f_rueda > 0:
            p_motor = p_rueda / moto.eta_trans
            p_max = moto.par(rpm) * rpm * 2 * math.pi / 60
            carga = min(p_motor / p_max, 1.0) if p_max > 0 else 0.0
            p_comb = (p_motor + moto.potencia_rozamiento(rpm)) / moto.eta_ind
            trabajo_traccion += f_rueda * ds[i]
            f_freno = 0.0
        else:
            p_motor, carga = 0.0, 0.0
            # Retención del motor; el resto lo hacen los frenos
            par_ret = 3 + 0.0012 * rpm
            f_ret = par_ret * moto.relacion_total(marcha) / moto.r_rueda
            f_freno = max(0.0, -f_rueda - f_ret)
            e_freno += f_freno * ds[i]
            corte_inyeccion = rpm > 2000
            p_comb = 0.0 if corte_inyeccion else moto.potencia_rozamiento(moto.rpm_ralenti) / moto.eta_ind

        p_comb *= factor_consumo
        litros = p_comb * dt / moto.pci_j_kg / moto.dens_gasolina
        r_i = ruta.radio[i + 1]
        a_lat = v1 * v1 / r_i if not math.isinf(r_i) else 0.0
        trabajo_neumatico += (abs(masa * acc) + masa * a_lat) * ds[i]

        # Espera en parada con el motor al ralentí
        if ruta.parada[i + 1] and i + 1 < n - 1:
            t_esp = esc.espera_parada_s
            litros += factor_consumo * moto.potencia_rozamiento(moto.rpm_ralenti) / moto.eta_ind \
                * t_esp / moto.pci_j_kg / moto.dens_gasolina
        else:
            t_esp = 0.0

        t += dt + t_esp
        comb_l += litros
        filas.append((
            ruta.s[i + 1] / 1000, t, v1 * 3.6, acc, a_lat,
            math.degrees(math.atan(a_lat / G)), marcha, rpm, p_motor / 1000, carga * 100,
            litros, comb_l, f_freno * ds[i], ruta.elev[i + 1], pend * 100, ruta.tramo[i + 1],
        ))

    df = pd.DataFrame(filas, columns=[
        "km", "tiempo_s", "velocidad_kmh", "acel_long", "acel_lat", "inclinacion_deg",
        "marcha", "rpm", "potencia_kw", "carga_pct", "litros_tramo", "litros_acum",
        "energia_freno_j", "cota_m", "pendiente_pct", "tramo",
    ])
    df.attrs["masa_kg"] = masa
    df.attrs["trabajo_traccion_j"] = trabajo_traccion
    df.attrs["trabajo_neumatico_j"] = trabajo_neumatico
    df.attrs["energia_freno_j"] = e_freno
    return df


def resumen(df: pd.DataFrame) -> dict:
    dist = float(df["km"].iloc[-1])
    litros = float(df["litros_acum"].iloc[-1])
    return {
        "distancia_km": dist,
        "tiempo_min": float(df["tiempo_s"].iloc[-1] / 60),
        "vel_media_kmh": dist / (df["tiempo_s"].iloc[-1] / 3600),
        "vel_max_kmh": float(df["velocidad_kmh"].max()),
        "litros": litros,
        "l_100km": 100 * litros / dist,
        "km_l": dist / litros if litros > 0 else float("nan"),
        "inclinacion_max_deg": float(df["inclinacion_deg"].max()),
        "frenadas_fuertes": int(((df["acel_long"] < -4.0) & (df["acel_long"].shift(1) >= -4.0)).sum()),
        "rpm_media": float(np.average(df["rpm"], weights=df["tiempo_s"].diff().fillna(df["tiempo_s"].iloc[0]))),
        # Indicadores por km para el desgaste
        "freno_kj_km": df.attrs["energia_freno_j"] / 1000 / dist,
        "traccion_kj_km": df.attrs["trabajo_traccion_j"] / 1000 / dist,
        "neumatico_kj_km": df.attrs["trabajo_neumatico_j"] / 1000 / dist,
    }


def consumo_perfil(moto: Moto, t: np.ndarray, v: np.ndarray, pendiente: np.ndarray,
                   masa: float, factor_consumo: float = 1.0, esc: Escenario | None = None) -> dict:
    """Aplica el mismo modelo de fuerzas y de consumo a un perfil de velocidad MEDIDO.

    En lugar de inventar el perfil a partir de la ruta (``simular``), usa el que ha
    registrado el GPS: t [s], v [m/s] y pendiente [tanto por uno] por punto.
    Devuelve los litros y los indicadores de desgaste por km, comparables con los
    de ``resumen``. Es el modelo que se valida con los repostajes.
    """
    from .escenarios import ESCENARIO_REFERENCIA
    esc = esc or ESCENARIO_REFERENCIA
    m_rot = 1.05
    litros = e_freno = trabajo_traccion = 0.0
    dist = 0.0
    for i in range(len(t) - 1):
        dt = float(t[i + 1] - t[i])
        if dt <= 0:
            continue
        v0, v1 = float(v[i]), float(v[i + 1])
        vm = 0.5 * (v0 + v1)
        ds = vm * dt
        dist += ds
        if vm < 1.5:  # parado o arrancando: ralentí
            p_comb = moto.potencia_rozamiento(moto.rpm_ralenti) / moto.eta_ind
        else:
            acc = (v1 - v0) / dt
            f_rueda = masa * m_rot * acc + _resistencias(moto, masa, esc, vm, float(pendiente[i]))
            marcha = _elegir_marcha(moto, vm, f_rueda, esc.rpm_cambio)
            rpm = max(moto.rpm(vm, marcha), moto.rpm_ralenti)
            if f_rueda > 0:
                p_motor = f_rueda * vm / moto.eta_trans
                p_comb = (p_motor + moto.potencia_rozamiento(rpm)) / moto.eta_ind
                trabajo_traccion += f_rueda * ds
            else:
                par_ret = 3 + 0.0012 * rpm
                f_ret = par_ret * moto.relacion_total(marcha) / moto.r_rueda
                e_freno += max(0.0, -f_rueda - f_ret) * ds
                p_comb = 0.0 if rpm > 2000 else moto.potencia_rozamiento(moto.rpm_ralenti) / moto.eta_ind
        litros += factor_consumo * p_comb * dt / moto.pci_j_kg / moto.dens_gasolina
    km = dist / 1000
    return {
        "km_perfil": km,
        "litros": litros,
        "km_l": km / litros if litros > 0 else float("nan"),
        "freno_kj_km": e_freno / 1000 / km if km > 0 else 0.0,
        "traccion_kj_km": trabajo_traccion / 1000 / km if km > 0 else 0.0,
    }
