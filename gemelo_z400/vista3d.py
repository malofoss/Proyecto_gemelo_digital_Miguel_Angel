"""Vista 3D estática de la moto: cada componente con su desgaste y su recomendación.

El visor (vista3d.html, three.js) muestra el modelo glTF de la maqueta, se puede girar
con el ratón y coloca un punto en cada componente sustituible con una etiqueta:
desgaste, motivo, fecha y km previstos del cambio y, si el gemelo tiene una
recomendación para ese elemento de la maqueta, la recomendación y en qué se basa.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .catalogo import elemento_por_mantenimiento

PLANTILLA = Path(__file__).with_name("vista3d.html")
MODELOS = Path(__file__).resolve().parent.parent / "static" / "modelos"
MODELO = "z1000"


def modelo_descargado(archivo: str = MODELO) -> dict | None:
    """Configuración del modelo static/modelos/<archivo>.glb (ajustes y crédito en el .json).

    Si el archivo no está, el visor muestra una moto hecha con formas básicas.
    """
    glb = MODELOS / f"{archivo}.glb"
    if not glb.exists():
        return None
    cfg_path = glb.with_suffix(".json")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    return {"url": f"/app/static/modelos/{glb.name}?v={int(glb.stat().st_mtime)}", **cfg}


def _recomendacion_de(elemento: str | None, recomendaciones: list[dict]) -> dict | None:
    """Primera recomendación (ya vienen ordenadas por prioridad) cuyo elemento cubre este."""
    if not elemento:
        return None
    for r in recomendaciones:
        for patron in str(r.get("elemento", "")).split(" / "):
            patron = patron.strip()
            if patron == elemento or (patron.endswith("*") and elemento.startswith(patron[:-1])):
                return r
    return None


def componentes(mant: pd.DataFrame, recomendaciones: list[dict] | None = None) -> list[dict]:
    recomendaciones = recomendaciones or []
    elems = elemento_por_mantenimiento()
    salida = []
    for _, f in mant.iterrows():
        elemento = f.get("elemento") if "elemento" in mant and pd.notna(f.get("elemento")) else \
            elems.get(f["clave"], {}).get("id")
        rec = _recomendacion_de(elemento, recomendaciones)
        fecha = f.get("fecha_prevista")
        salida.append({
            "clave": f["clave"], "componente": f["componente"], "elemento": elemento,
            "nivel": f["nivel"], "motivo": f.get("motivo"),
            "desgaste_pct": None if pd.isna(f.get("desgaste_pct")) else float(f["desgaste_pct"]),
            "fecha_prevista": None if fecha is None or (not isinstance(fecha, str) and pd.isna(fecha)) else str(fecha)[:10],
            "km_previstos": None if pd.isna(f.get("km_previstos")) else float(f["km_previstos"]),
            "nota": (f.get("nota") or "") + (" (supuesto)" if f.get("supuesto") else ""),
            "recomendacion": rec["recomendacion"] if rec else None,
            "basado_en": rec["basado_en"] if rec else None,
        })
    return salida


def html_vista3d(mant: pd.DataFrame, recomendaciones: list[dict] | None, titulo: str, subtitulo: str,
                 modelo: str = MODELO) -> str:
    datos = {"titulo": titulo, "subtitulo": subtitulo, "componentes": componentes(mant, recomendaciones),
             "modelo": modelo_descargado(modelo)}
    return PLANTILLA.read_text(encoding="utf-8").replace("__DATOS__", json.dumps(datos, ensure_ascii=False))
