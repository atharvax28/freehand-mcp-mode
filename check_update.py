"""SessionStart hook: say when FreeHand has a newer release than the image is built from. Never upgrades."""
import json
import os
import re
import subprocess
import time
from pathlib import Path

REPO = "https://github.com/microsoft/FreeHand"
DOCKERFILE = Path(__file__).resolve().parent / "Dockerfile"
CACHE = Path(os.environ["LOCALAPPDATA"], "freehand-mcp", "latest-release.json")
DAY_S = 86_400


def version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def newest(ls_remote: str) -> str | None:
    found = re.findall(r"refs/tags/v(\d+\.\d+\.\d+)$", ls_remote, re.MULTILINE)
    return max(found, key=version) if found else None


def notice(dockerfile: str, latest: str | None) -> str | None:
    pinned = re.search(r'freehand\.version="([\d.]+)"', dockerfile)
    commit = re.search(r"FreeHand@([0-9a-f]{40})", dockerfile)
    if not pinned or not commit:
        return "FreeHand update check cannot find the pinned version in the Dockerfile"
    if latest is None or version(latest) <= version(pinned[1]):
        return None
    return (f"FreeHand {latest} is out; the freehand server runs {pinned[1]}. "
            f"Read the changes before upgrading: {REPO}/compare/{commit[1][:7]}...v{latest}")


def latest_release() -> str | None:
    """Asked at most once a day, so a session start is not slowed by the network."""
    if CACHE.exists() and time.time() - CACHE.stat().st_mtime < DAY_S:
        cached = json.loads(CACHE.read_text(encoding="utf-8"))["latest"]
        return str(cached) if cached else None
    listing = subprocess.run(["git", "ls-remote", "--tags", REPO], capture_output=True, text=True, check=True,
                             timeout=8, stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    latest = newest(listing.stdout)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps({"latest": latest}), encoding="utf-8")
    return latest


if __name__ == "__main__":
    try:
        release = latest_release()
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        release = None  # offline or a damaged cache: a startup hook must not get in the way
    if message := notice(DOCKERFILE.read_text(encoding="utf-8"), release):
        print(json.dumps({"systemMessage": message}))
