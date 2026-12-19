"""freehand-mcp-mode: FreeHand in a container, for any AI agent.

  freehand-mcp-mode setup --roots <folder> [...]     register your agents, get the image, sign in to ChatGPT
  freehand-mcp-mode serve                            the MCP server (your agent starts this)
  freehand-mcp-mode login                            sign in again
  freehand-mcp-mode terminal <folder> [args...]      FreeHand's own screen
  freehand-mcp-mode check-update                     say if FreeHand has a newer release
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from freehand_mcp.core import IMAGE

PACKAGE = Path(__file__).resolve().parent


def ensure_image() -> None:
    """Use the image if it is here, else download it, else build it."""
    def docker(*args: str, timeout: int, quiet: bool = False) -> int:
        return subprocess.run(["docker", *args], capture_output=quiet, timeout=timeout,
                              stdin=subprocess.DEVNULL).returncode

    if docker("version", timeout=60, quiet=True) != 0:
        raise OSError("Docker is not running, or your user is not allowed to use it")
    if docker("image", "inspect", IMAGE, timeout=60, quiet=True) == 0:
        return
    if docker("pull", IMAGE, timeout=1800) == 0:
        return
    print("No prebuilt image for this version. Building it here, which takes a few minutes.")
    with tempfile.TemporaryDirectory() as empty:  # the Dockerfile copies nothing, so the context stays empty
        if docker("build", "-t", IMAGE, "-f", str(PACKAGE / "Dockerfile"), empty, timeout=3600) != 0:
            raise OSError("the image did not build")


def setup(args: list[str]) -> int:
    from freehand_mcp import install, login
    from freehand_mcp.server import home_dir

    failed = install.main(args)  # first, so a wrong --roots is reported before any download
    ensure_image()
    if not (home_dir() / "auth.json").exists():
        login.main()
    return failed


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    command, rest = (args[0], args[1:]) if args else ("help", [])
    try:
        match command:
            case "setup":
                return setup(rest)
            case "serve":
                from freehand_mcp import server
                server.main()
            case "login":
                from freehand_mcp import login
                ensure_image()
                login.main()
            case "terminal" if rest:
                from freehand_mcp import server
                return server.terminal(rest[0], rest[1:])
            case "check-update":
                from freehand_mcp import check_update
                check_update.main()
            case _:
                print(__doc__)
                return 0 if command in ("help", "-h", "--help") else 2
    except FileNotFoundError as error:
        print(f"Not found: {error.filename}. Is Docker installed?", file=sys.stderr)
        return 1
    except (OSError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0
