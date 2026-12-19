"""Linux with a plain Docker engine: the container must write files as you, not as root. Needs the image."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from freehand_mcp.core import IMAGE, docker_argv
from freehand_mcp.server import container_user


def image_ready() -> bool:
    try:
        return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@pytest.mark.skipif(sys.platform != "linux" or not image_ready(), reason="needs Linux, Docker and the image")
def test_freehand_starts_and_writes_files_as_you(tmp_path: Path) -> None:
    project, home, empty = tmp_path / "project", tmp_path / "home", tmp_path / "empty"
    project.mkdir()
    home.mkdir()
    empty.write_bytes(b"")
    user = container_user()
    if not user:
        pytest.skip("Docker Desktop or rootless Docker maps ownership itself")
    script = ("set -e; freehand --version; freehand sessions; git init -q; printf 'a\\nb\\n' > made.txt; "
              "git add made.txt; git status --porcelain")
    argv = docker_argv(project=project, home=home, name=f"freehand-mcp-test-{os.getpid()}", image=IMAGE,
                       args=["-c", script], empty_file=empty, user=user)
    argv.insert(argv.index(IMAGE), "--entrypoint=sh")
    done = subprocess.run(argv, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr
    assert (project / "made.txt").stat().st_uid == os.getuid()
    assert (project / "made.txt").read_bytes() == b"a\nb\n"
