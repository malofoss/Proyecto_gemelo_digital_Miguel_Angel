"""Modelo de diagnóstico (MOD-003): reglas que ligan señales y estados con modos de fallo.

La tabla FMECA asigna a cada modo de fallo un elemento de la maqueta, la señal o
el dato que lo delata y una severidad (S), ocurrencia (O) y detectabilidad (D)
de 1 a 10. NPR = S·O·D ordena las recomendaciones.

``evaluar`` recibe el estado calculado por el gemelo (mantenimiento, validación
del consumo, calidad del último viaje) y devuelve los modos de fallo activos,
cada uno con la recomendación y los datos en que se basa.
"""
from __future__ import annotations

FMECA = [
    {"id": "FM-01", "elemento": "Z400.RUEDAS.NEU_*", "modo": "Goma envejecida (endurecida, cuarteada)",
     "efecto": "Menos agarre, sobre todo en mojado", "senal": "Fecha de montaje (maqueta) frente a 5 y 6 años",
     "S": 8, "O": 6, "D": 3},
    {"id": "FM-02", "elemento": "Z400.RUEDAS.NEU_*", "modo": "Banda de rodadura gastada",
     "efecto": "Menos agarre y aquaplaning", "senal": "km × factor de uso de neumático (viajes GPS)",
     "S": 8, "O": 5, "D": 4},
    {"id": "FM-03", "elemento": "Z400.FRENOS.PAST_*", "modo": "Pastillas gastadas",
     "efecto": "Más distancia de frenado y daño al disco", "senal": "km × factor de frenos (energía disipada por km)",
     "S": 9, "O": 3, "D": 4},
    {"id": "FM-04", "elemento": "Z400.FRENOS.LIQUIDO", "modo": "Líquido de frenos con humedad",
     "efecto": "Fading y tacto esponjoso", "senal": "Meses desde el último cambio (24 máx.) o sin registro",
     "S": 9, "O": 5, "D": 7},
    {"id": "FM-05", "elemento": "Z400.TRANS.KIT", "modo": "Cadena estirada o piñones gastados",
     "efecto": "Tirones, ruido, riesgo de salto de cadena", "senal": "km × factor de cadena (trabajo de tracción)",
     "S": 7, "O": 4, "D": 4},
    {"id": "FM-06", "elemento": "Z400.MOTOR.ACEITE", "modo": "Aceite degradado",
     "efecto": "Más desgaste del motor", "senal": "Meses o km desde el último cambio",
     "S": 6, "O": 5, "D": 3},
    {"id": "FM-07", "elemento": "Z400", "modo": "Consumo anómalo",
     "efecto": "Gasto extra y posible avería incipiente",
     "senal": "Consumo real del repostaje más de un 15 % por encima del que predice el modelo para esa conducción",
     "causas": "presión baja de neumáticos, cadena seca o muy tensa, freno que roza, filtro de aire sucio",
     "S": 5, "O": 4, "D": 5},
    {"id": "FM-08", "elemento": "Z400.SENS.MOVIL", "modo": "Posición GPS poco fiable",
     "efecto": "km y desgaste mal estimados", "senal": "Más de un 10 % de muestras con K≠0 en el último viaje",
     "S": 4, "O": 4, "D": 2},
    {"id": "FM-09", "elemento": "Z400.SENS.MOVIL", "modo": "Batería del móvil baja en ruta",
     "efecto": "Pérdida de datos del viaje", "senal": "Z400.MOVIL.bateria < 20 %",
     "S": 3, "O": 4, "D": 2},
    {"id": "FM-10", "elemento": "Z400.FRENOS.LIQUIDO / Z400.MOTOR.REFRIGERANTE", "modo": "Sin registro de mantenimiento",
     "efecto": "El gemelo no puede predecir ese componente", "senal": "Componente sin fecha del último cambio",
     "S": 5, "O": 6, "D": 8},
]
_POR_ID = {f["id"]: f for f in FMECA}


def npr(fm: dict) -> int:
    return fm["S"] * fm["O"] * fm["D"]


def _activo(fid: str, nivel: str, texto: str, base: str, limite=None, hoy=None) -> dict:
    fm = _POR_ID[fid]
    dias = (limite - hoy).days if hasattr(limite, "toordinal") and hoy else None
    return {"fmeca": fid, "modo": fm["modo"], "elemento": fm["elemento"], "nivel": nivel,
            "npr": npr(fm), "recomendacion": texto, "basado_en": base,
            "fecha_limite": limite.isoformat() if hasattr(limite, "isoformat") else None, "dias_restantes": dias}


def evaluar(mant: list[dict], validacion: dict | None, ultimo_viaje: dict | None, hoy=None) -> list[dict]:
    """mant: filas de ``mantenimiento.evaluar`` como dicts. Devuelve modos de fallo activos,
    primero por nivel, después lo que vence en menos de 30 días y después por NPR."""
    from datetime import date
    hoy = hoy or date.today()
    activos = []
    por_clave = {m["clave"]: m for m in mant}

    def fecha(m):
        f = m.get("fecha_prevista")
        return f.strftime("%d/%m/%Y") if hasattr(f, "strftime") else str(f)

    # Neumáticos: edad y desgaste
    neu = [por_clave[c] for c in ("neumatico_del", "neumatico_tras") if c in por_clave]
    viejos = [m for m in neu if m["nivel"] in ("cambiar", "atención")
              and ("tiempo" in str(m["motivo"]) or "edad" in str(m["motivo"]))]
    if viejos:
        nivel = "cambiar" if any(m["nivel"] == "cambiar" for m in viejos) else "atención"
        nombres = " y ".join(m["componente"].lower() for m in viejos)
        activos.append(_activo("FM-01", nivel,
            f"Cambiar {nombres} {'ya' if nivel == 'cambiar' else 'antes del ' + fecha(viejos[0])}: la goma "
            f"llega a los 6 años aunque le quede dibujo.",
            f"Fecha de montaje {viejos[0].get('meses_desde')} meses atrás (maqueta/estado); límite de 72 meses.",
            viejos[0].get("fecha_prevista"), hoy))
    gastados = [m for m in neu if m["nivel"] in ("cambiar", "atención") and str(m["motivo"]).startswith("kilómetros")
                and m not in viejos]
    if gastados:
        activos.append(_activo("FM-02", gastados[0]["nivel"],
            f"Revisar el dibujo del {gastados[0]['componente'].lower()} ({gastados[0]['desgaste_pct']:.0f} % de vida estimada).",
            "km desde el cambio × factor de uso calculado con los viajes GPS.", gastados[0].get("fecha_prevista"), hoy))

    for clave, fid in (("pastillas_del", "FM-03"), ("pastillas_tras", "FM-03"), ("kit_transmision", "FM-05"),
                       ("aceite_filtro", "FM-06")):
        m = por_clave.get(clave)
        if m and m["nivel"] in ("cambiar", "atención"):
            verbo = "Cambiar" if m["nivel"] == "cambiar" else "Revisar pronto"
            activos.append(_activo(fid, m["nivel"],
                f"{verbo}: {m['componente'].lower()} ({m['desgaste_pct']:.0f} %, límite previsto {fecha(m)}).",
                f"{m['motivo']}: {m.get('km_desde')} km y {m.get('meses_desde')} meses desde el último cambio.",
                m.get("fecha_prevista"), hoy))

    m = por_clave.get("liquido_frenos")
    if m and m["nivel"] in ("cambiar", "atención"):
        activos.append(_activo("FM-04", m["nivel"], f"Cambiar el líquido de frenos (límite {fecha(m)}).",
                               f"{m.get('meses_desde')} meses desde el último cambio; intervalo de 24 meses.",
                               m.get("fecha_prevista"), hoy))
    sin = [x for x in mant if x["nivel"] == "sin datos"]
    if sin:
        activos.append(_activo("FM-10", "atención",
            "Preguntar al taller cuándo se cambiaron: " + ", ".join(x["componente"].lower() for x in sin) +
            ". Mientras tanto, conviene cambiarlos por precaución si no hay constancia.",
            "Componentes sin fecha de último cambio en el estado de la moto."))

    if validacion:
        anom = [i for i in validacion.get("intervalos", []) if i.get("anomalo")]
        if anom:
            i = anom[-1]
            activos.append(_activo("FM-07", "atención",
                f"El último depósito gastó un {100 * i['error_rel_litros']:.0f} % más de lo que predice el modelo "
                f"para cómo has conducido. Revisa: {_POR_ID['FM-07']['causas']}.",
                f"Repostaje del {i['hasta']}: {i['km_l_real']:.1f} km/L reales frente a "
                f"{i['km_l_previsto']:.1f} km/L previstos con los viajes GPS."))

    if ultimo_viaje:
        tot = ultimo_viaje.get("muestras_total") or 0
        malas = ultimo_viaje.get("muestras_descartadas") or 0
        if tot and malas / tot > 0.10:
            activos.append(_activo("FM-08", "atención",
                "Revisa el soporte y los ajustes de OwnTracks: muchas posiciones del último viaje no eran fiables.",
                f"{malas} de {tot} muestras con K≠0."))
        b = ultimo_viaje.get("bateria_min")
        if b is not None and b < 20:
            activos.append(_activo("FM-09", "info", "Carga el móvil antes de salir: en el último viaje bajó del 20 %.",
                                   f"Z400.MOVIL.bateria mínima {b:.0f} %."))

    orden = {"cambiar": 0, "atención": 1, "info": 2}
    def urgente(a):
        return 0 if a["dias_restantes"] is not None and a["dias_restantes"] <= 30 else 1
    return sorted(activos, key=lambda a: (orden.get(a["nivel"], 3), urgente(a), -a["npr"]))
