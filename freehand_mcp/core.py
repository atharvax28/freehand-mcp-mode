"""Pure decisions: which folders may be mounted, what gets run, and what the output means."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum, auto
from pathlib import Path, PurePosixPath
from typing import Any, assert_never

from freehand_mcp import __version__

IMAGE = f"ghcr.io/atharvax28/freehand-mcp-mode:{__version__}"
# Files in a project that can make code run on the host.
PROTECTED = (".git/config", ".git/config.worktree", ".git/commondir", ".git/hooks", ".claude", ".vscode", ".mcp.json")
CONTAINER_HOME = "/freehand-home"


def data_dir() -> Path:
    """Settings, sign-in and sessions live here. Windows has LOCALAPPDATA; elsewhere it is ~/.local/share."""
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share", "freehand-mcp")


class Effort(StrEnum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    XHIGH = "xhigh"
    MAX = "max"


class Command(StrEnum):
    """Allowlist. login, logout, update, web and acp are left out on purpose."""

    SESSIONS = "sessions"
    MODELS = "models"
    SKILLS = "skills"
    MCP = "mcp"
    TRACE = "trace"
    STATS = "stats"
    DOCTOR = "doctor"
    STATUS = "status"
    GC = "gc"
    CHECK = "check"


class Refusal(StrEnum):
    NOT_A_DIRECTORY = auto()
    OUTSIDE_ROOTS = auto()
    SERVER_DIR = auto()
    BAD_PATH = auto()
    BAD_SESSION = auto()
    SESSION_AND_CONTINUE = auto()
    EMPTY_TASK = auto()
    HOME_IN_ROOT = auto()
    SCHEMA = auto()
    NO_DOCKER = auto()
    DAEMON_DOWN = auto()
    NO_IMAGE = auto()
    NO_ROOTS = auto()


class Refused(Exception):
    def __init__(self, kind: Refusal, detail: str = "") -> None:
        self.kind = kind
        self.detail = detail
        super().__init__(describe(kind, detail))


def describe(kind: Refusal, detail: str) -> str:
    match kind:
        case Refusal.NOT_A_DIRECTORY:
            return f"Not an existing folder: {detail}"
        case Refusal.OUTSIDE_ROOTS:
            return f"Folder must be strictly inside an allowed root (FREEHAND_MCP_ROOTS): {detail}"
        case Refusal.SERVER_DIR:
            return f"Folder overlaps this MCP server's own folder: {detail}"
        case Refusal.BAD_PATH:
            return f"Docker cannot mount a path with a comma or double quote: {detail}"
        case Refusal.BAD_SESSION:
            return f"Session id may only hold letters, digits, _ and -: {detail}"
        case Refusal.SESSION_AND_CONTINUE:
            return "Give session or continue_last, not both"
        case Refusal.EMPTY_TASK:
            return "Task is empty"
        case Refusal.HOME_IN_ROOT:
            return f"FREEHAND_MCP_HOME must not be inside (or contain) an allowed root: {detail}"
        case Refusal.SCHEMA:
            return f"FreeHand sent an event schema this server does not know: {detail}"
        case Refusal.NO_DOCKER:
            return "The docker command was not found; install Docker"
        case Refusal.DAEMON_DOWN:
            return "Docker is not running, or your user is not allowed to use it"
        case Refusal.NO_IMAGE:
            return f"Image {detail} is missing. Run: freehand-mcp-mode setup --roots <folder>"
        case Refusal.NO_ROOTS:
            return "No folders are allowed yet. Run: freehand-mcp-mode setup --roots <folder>"
        case _:
            assert_never(kind)


def resolve_project(folder: str, roots: Sequence[str | Path], server_dir: str | Path) -> Path:
    # realpath first, so a junction or symlink is judged by where it really points.
    project = Path(os.path.realpath(folder))
    if not folder.strip() or not project.is_dir():
        raise Refused(Refusal.NOT_A_DIRECTORY, folder)
    real_roots = [Path(os.path.realpath(r)) for r in roots]
    if not any(project != r and project.is_relative_to(r) for r in real_roots):
        raise Refused(Refusal.OUTSIDE_ROOTS, str(project))
    server = Path(os.path.realpath(server_dir))
    if project.is_relative_to(server) or server.is_relative_to(project):
        raise Refused(Refusal.SERVER_DIR, str(project))
    _mountable(str(project))
    return project


def _mountable(path: str) -> str:
    if "," in path or '"' in path:  # `docker --mount` is CSV
        raise Refused(Refusal.BAD_PATH, path)
    return path


def container_path(project: Path) -> str:
    """A distinct path per project, because FreeHand keys its sessions by cwd."""
    drive = project.drive.rstrip(":").strip("\\/").replace("\\", "/").lower()
    return str(PurePosixPath("/w", drive, *project.parts[1:]))


@dataclass(frozen=True)
class Request:
    session: str | None = None
    continue_last: bool = False
    model: str | None = None
    effort: Effort | None = None
    provider: str | None = None


def freehand_args(request: Request) -> list[str]:
    args = ["-p", "-", "--json"]
    if request.session is not None:
        if request.continue_last:
            raise Refused(Refusal.SESSION_AND_CONTINUE)
        if not re.fullmatch(r"[A-Za-z0-9_-]+", request.session):
            raise Refused(Refusal.BAD_SESSION, request.session)
        args.append(f"--resume={request.session}")
    if request.continue_last:
        args.append("--continue")
    for flag, value in (("model", request.model), ("effort", request.effort), ("provider", request.provider)):
        if value:
            args.append(f"--{flag}={value}")
    return args


def docker_argv(
    *,
    project: Path,
    home: Path,
    name: str,
    image: str,
    args: Sequence[str],
    protected: Sequence[str] = (),
    env_files: Sequence[str] = (),
    home_readonly: Sequence[str] = (),
    empty_file: Path,
    tty: bool = False,
    user: str = "",
    crlf: bool = False,
) -> list[str]:
    inside = container_path(project)

    def mount(source: Path, target: str, readonly: bool = False) -> list[str]:
        spec = f"type=bind,source={_mountable(str(source))},target={_mountable(target)}"
        return ["--mount", spec + (",readonly" if readonly else "")]

    argv = ["docker", "run", "--rm", "-i", *(["-t"] if tty else []), "--pull=never", "--name", name,
            "--memory", "4g", "--cpus", "4", "--pids-limit", "1024",
            *mount(project, inside), *mount(home, CONTAINER_HOME)]
    if user:  # a uid with no passwd entry has no home folder or name of its own
        argv[2:2] = ["--user", user, "-e", "HOME=/tmp", "-e", "USER=freehand", "-e", "LOGNAME=freehand"]
    if crlf:  # the image has a second git config for checkouts made on Windows
        argv[2:2] = ["-e", "GIT_CONFIG_SYSTEM=/etc/gitconfig-windows"]
    for rel in home_readonly:
        argv += mount(home / rel, f"{CONTAINER_HOME}/{rel}", readonly=True)
    for rel in protected:
        argv += mount(project / rel, f"{inside}/{rel}", readonly=True)
    for rel in env_files:
        argv += mount(empty_file, f"{inside}/{rel}", readonly=True)
    return [*argv, "-w", inside, image, *args]


@dataclass
class RunResult:
    session: str | None = None
    status: str | None = None
    summary: str | None = None
    model: str | None = None
    usage: dict[str, Any] | None = None

    def feed(self, line: str) -> int | None:
        """Take one stdout line; return the turn number when it announces a model call."""
        try:
            event = json.loads(line)
        except ValueError:
            return None
        if not isinstance(event, dict):
            return None
        match event.get("type"):
            case "session":
                if event.get("schema") != 1:
                    raise Refused(Refusal.SCHEMA, str(event.get("schema")))
                self.session = event.get("id")
            case "model_call":
                return event.get("turn")
            case "result":
                self.status = event.get("status")
                self.summary = event.get("summary")
                self.model = event.get("model")
                self.usage = event.get("usage")
        return None
