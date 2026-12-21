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

# Point d'entrée local unique (pas de secours vers un ancien package src).
root_dir = os.path.dirname(os.path.abspath(__file__))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "story":
    from tools.shorty3_story import main as story_main
    sys.exit(story_main(sys.argv[2:]))

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "project":
    from tools.shorty3 import main as project_main
    sys.exit(project_main(sys.argv[2:]))

from tools.cli import main
from config import VERSION

__version__ = VERSION
__all__ = ["main", "VERSION"]

if __name__ == "__main__":
    main()
