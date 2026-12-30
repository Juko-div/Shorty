import os
import sys

src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)
import atexit
import os
import shutil
import tempfile

# No test may read, use or replace the account that the user connected on this PC.
os.environ["SHORTY_ACCOUNT"] = tempfile.mkdtemp(prefix="shorty_account_")
atexit.register(shutil.rmtree, os.environ["SHORTY_ACCOUNT"], ignore_errors=True)
