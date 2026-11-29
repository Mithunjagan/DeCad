"""Native KiCad/OrCAD install locations for eval scripts, read from configuration.

Values come from the process environment, then backend/.env (S2SDN_KICAD_DIR, ORCAD_ROOT).
"""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / 'backend/.env')


def kicad_dir():
    value = os.getenv('S2SDN_KICAD_DIR')
    if not value:
        raise SystemExit('Set S2SDN_KICAD_DIR in backend/.env to the KiCad installation root.')
    return Path(value)


def kicad_env():
    """The KICAD_* variables start-native.ps1 sets for the backend."""
    kicad = kicad_dir()
    return {'KICAD_CLI': str(kicad / 'bin/kicad-cli.exe'),
            'KICAD_SYMBOL_DIR': str(kicad / 'share/kicad/symbols'),
            'KICAD_FOOTPRINT_DIR': str(kicad / 'share/kicad/footprints'),
            'KICAD_PYTHON': str(kicad / 'bin/python.exe')}


def orcad_root():
    value = os.getenv('ORCAD_ROOT')
    if not value:
        raise SystemExit('Set ORCAD_ROOT in backend/.env to the OrCAD installation root (the parent of tools/).')
    return Path(value)
