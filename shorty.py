"""
Point d'entrée CLI principal de Shorty AI.
"""

import os
import sys

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")  # Its warnings hide what a command answers.

# Forcer l'encodage UTF-8 pour Windows PowerShell
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Point d'entrée local unique (pas de secours vers un ancien package src).
root_dir = os.path.dirname(os.path.abspath(__file__))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

from tools.cli import main
from config import VERSION

__version__ = VERSION
__all__ = ["main", "VERSION"]

if __name__ == "__main__":
    main()
