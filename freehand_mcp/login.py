"""Sign in with ChatGPT for this server (Docker up):  freehand-mcp-mode login

The browser step cannot finish inside a container, so FreeHand's sign-in module is read out of the image and run here.
"""
import importlib
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType

from freehand_mcp.core import IMAGE
from freehand_mcp.server import home_dir

SOURCE = "/usr/local/lib/python3.12/site-packages/freehand/runtime/auth.py"


def load_auth() -> ModuleType:
    code = subprocess.run(["docker", "run", "--rm", "--pull=never", "--entrypoint", "cat", IMAGE, SOURCE],
                          capture_output=True, check=True, timeout=120).stdout
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "freehand_auth.py").write_bytes(code)
        sys.path.insert(0, folder)
        try:
            return importlib.import_module("freehand_auth")
        finally:
            sys.path.remove(folder)


def main() -> None:
    auth = load_auth()
    # The folder is passed in because FreeHand's own default calls os.getuid, which Windows lacks.
    account, _ = auth.login(auth.Store(home_dir()))
    print("Signed in; plan usage allowed:", account.get("plan_usage"))
