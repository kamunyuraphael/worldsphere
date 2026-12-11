import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import common as C  # noqa: E402

# Build the model once if the artifacts are missing so the tests can run on a clean checkout.
if not os.path.exists(C.META_PATH):
    subprocess.run([sys.executable, os.path.join(ROOT, "model", "train.py")], check=True)
