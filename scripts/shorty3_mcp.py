"""Cwd-independent stdio launcher for a local Shorty checkout."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    os.environ.update(SHORTY_LOCAL_STT="1", SHORTY_ALLOW_CLOUD="0", HF_HUB_OFFLINE="1")
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    from tools.shorty3_mcp import main

    main()
