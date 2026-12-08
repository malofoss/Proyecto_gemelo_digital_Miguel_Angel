"""Estado de los componentes y mantenimiento predictivo.

Cada componente se desgasta por dos vías:
- Kilómetros "equivalentes": km recorridos × factor de uso. El factor sale de la
  simulación: cuánto más trabaja ese componente por km con el perfil de uso
  elegido que con el de referencia (ruta tipo, estilo normal, seco, solo).
    · neumáticos → trabajo de fuerzas longitudinales y laterales por km
    · frenos     → energía disipada en frenos por km
    · cadena     → trabajo de tracción por km (× suciedad/agua si llueve)
- Tiempo: el aceite, los líquidos y la goma de los neumáticos envejecen aunque
  la moto no ruede.
El desgaste es el mayor de los dos porcentajes.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd


def meses_entre(a: date, b: date) -> float:
    return (b - a).days / 30.44


def evaluar(ficha: dict, estado: dict, factores: dict[str, float], hoy: date,
            km_anuales: float | None = None) -> pd.DataFrame:
    odo = estado["ultima_lectura"]["odometro_km"]
    km_anuales = km_anuales or estado["uso"]["km_anuales"]
    filas = []
    for clave, spec in ficha["mantenimiento"].items():
        if clave.startswith("_"):
            continue
        st = estado["componentes"].get(clave, {})
        fila = {"clave": clave, "componente": spec["nombre"], "nota": st.get("nota", ""),
                "supuesto": st.get("supuesto", False)}
        if not st.get("fecha"):
            fila.update(nivel="sin datos", desgaste_pct=None, motivo="Sin fecha del último cambio",
                        km_desde=None, meses_desde=None, fecha_prevista=None, km_previstos=None)
            filas.append(fila)
            continue

        f_ult = date.fromisoformat(st["fecha"])
        km_desde = odo - (st["km"] or 0)
        meses = meses_entre(f_ult, hoy)
        factor = factores.get(spec.get("factor") or "", 1.0)

        pct_km = 100 * km_desde * factor / spec["km"] if spec.get("km") else 0.0
        pct_t = 100 * meses / spec["meses"] if spec.get("meses") else 0.0
        pct = max(pct_km, pct_t)
        motivo = "kilómetros" if pct_km >= pct_t else "tiempo"

        # Proyección: cuándo llega al 100 % con el uso previsto
        candidatos = []
        if spec.get("km"):
            km_rest = max(spec["km"] / factor - km_desde, 0.0)
            candidatos.append(hoy + timedelta(days=365.25 * km_rest / max(km_anuales, 1)))
        if spec.get("meses"):
            candidatos.append(f_ult + timedelta(days=30.44 * spec["meses"]))
        prevista = min(candidatos) if candidatos else None
        km_prev = odo + km_anuales * max((prevista - hoy).days, 0) / 365.25 if prevista else None

        aviso = spec.get("aviso_meses")
        if pct >= 100:
            nivel = "cambiar"
        elif pct >= 80 or (aviso and meses >= aviso):
            nivel = "atención"
        else:
            nivel = "ok"
        if aviso and meses >= aviso and motivo == "kilómetros" and pct_t > 0:
            motivo = f"kilómetros y edad ({meses / 12:.1f} años)"

        fila.update(nivel=nivel, desgaste_pct=round(pct, 1), motivo=motivo, km_desde=km_desde,
                    meses_desde=round(meses, 1), fecha_prevista=prevista,
                    km_previstos=round(km_prev) if km_prev else None)
        filas.append(fila)

    orden = {"cambiar": 0, "atención": 1, "sin datos": 2, "ok": 3}
    df = pd.DataFrame(filas)
    df["_o"] = df["nivel"].map(orden)
    return df.sort_values(["_o", "desgaste_pct"], ascending=[True, False]).drop(columns="_o")
