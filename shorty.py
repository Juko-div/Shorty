"""
Point d'entrée CLI principal de Shorty AI.
"""

import os
import sys

# Forcer l'encodage UTF-8 pour Windows PowerShell
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Ajout du répertoire courant et de src au sys.path
root_dir = os.path.dirname(os.path.abspath(__file__))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

src_dir = os.path.join(root_dir, "src")
if src_dir not in sys.path:
    sys.path.insert(1, src_dir)

try:
    from tools.cli import main
    from config import VERSION
except ImportError:
    from shorty.cli import main
    from shorty.config import VERSION

__version__ = VERSION
__all__ = ["main", "VERSION"]

if __name__ == "__main__":
    main()
