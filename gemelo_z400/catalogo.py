"""Catálogo de tags y maqueta digital: carga y consultas."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATOS = Path(__file__).resolve().parent.parent / "datos"


@lru_cache(maxsize=None)
def catalogo(ruta: str | None = None) -> dict:
    p = Path(ruta) if ruta else DATOS / "tags.json"
    return json.loads(p.read_text(encoding="utf-8"))


def tags_por_nombre(ruta: str | None = None) -> dict[str, dict]:
    return {t["tag"]: t for t in catalogo(ruta)["tags"]}


@lru_cache(maxsize=None)
def maqueta(ruta: str | None = None) -> dict:
    p = Path(ruta) if ruta else DATOS / "maqueta.json"
    return json.loads(p.read_text(encoding="utf-8"))


def elementos(nodo: dict | None = None, padre: str | None = None) -> list[dict]:
    """Aplana la maqueta: lista de elementos con su padre."""
    nodo = nodo or maqueta()
    fila = {k: v for k, v in nodo.items() if k != "hijos"}
    fila["padre"] = padre
    salida = [fila]
    for h in nodo.get("hijos", []):
        salida += elementos(h, nodo["id"])
    return salida


def elemento_por_mantenimiento() -> dict[str, dict]:
    """Clave de mantenimiento → elemento de la maqueta."""
    return {e["mantenimiento"]: e for e in elementos() if e.get("mantenimiento")}
