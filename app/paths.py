"""Ubicación de recursos en desarrollo y en el ejecutable de PyInstaller."""
import sys
from pathlib import Path


def resource_path(relative_path: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative_path
