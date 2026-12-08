"""Copia de seguridad y restauración de los datos del gemelo.

Guarda en un .zip la carpeta datos/ (entradas del propietario: estado, historial,
repostajes, rutas, maqueta, catálogo) y runtime/ (lago de datos, histórico y estado
del gemelo). Las bases SQLite se copian con la API de copia de SQLite, así que la
copia es coherente aunque los servicios estén en marcha.

Uso:
    python herramientas/copia_seguridad.py crear            → copias/gemelo_AAAAMMDD-HHMMSS.zip
    python herramientas/copia_seguridad.py listar
    python herramientas/copia_seguridad.py restaurar copias/gemelo_....zip
        (antes: docker compose stop; después: docker compose start)
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CARPETAS = ["datos", "runtime"]
COPIAS = RAIZ / "copias"


def crear(destino: Path = COPIAS) -> Path:
    destino.mkdir(exist_ok=True)
    zip_path = destino / f"gemelo_{datetime.now():%Y%m%d-%H%M%S}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z, tempfile.TemporaryDirectory() as tmp:
        for carpeta in CARPETAS:
            base = RAIZ / carpeta
            if not base.exists():
                continue
            for f in sorted(base.rglob("*")):
                if not f.is_file() or f.name.endswith(("-wal", "-shm", "-journal")):
                    continue
                rel = f.relative_to(RAIZ).as_posix()
                if f.suffix == ".sqlite":
                    copia = Path(tmp) / f.name
                    with sqlite3.connect(f) as origen, sqlite3.connect(copia) as dst:
                        origen.backup(dst)
                    z.write(copia, rel)
                else:
                    z.write(f, rel)
    print(f"Copia creada: {zip_path} ({zip_path.stat().st_size / 1e6:.1f} MB)")
    return zip_path


def restaurar(zip_path: Path) -> None:
    with zipfile.ZipFile(zip_path) as z:
        nombres = z.namelist()
        if not all(n.split("/")[0] in CARPETAS for n in nombres):
            sys.exit("El zip no parece una copia del gemelo")
        z.extractall(RAIZ)
    print(f"Restaurados {len(nombres)} ficheros desde {zip_path}. Arranca de nuevo: docker compose start")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    sub.add_parser("crear")
    sub.add_parser("listar")
    r = sub.add_parser("restaurar")
    r.add_argument("zip")
    a = ap.parse_args()
    if a.orden == "crear":
        crear()
    elif a.orden == "listar":
        for p in sorted(COPIAS.glob("gemelo_*.zip")):
            print(p.name, f"{p.stat().st_size / 1e6:.1f} MB")
    else:
        restaurar(Path(a.zip))


if __name__ == "__main__":
    main()
