"""stdio MCP server running FreeHand in a container that sees only one project folder."""

from __future__ import annotations

import asyncio
import functools
import hashlib
import json
import os
import subprocess
import sys
import uuid
from collections import deque
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from freehand_mcp.core import (IMAGE, PROTECTED, Command, Effort, Refusal, Refused, Request, RunResult, data_dir,
                               docker_argv, freehand_args, resolve_project)

PACKAGE = Path(__file__).resolve().parent
# The folder holding the package: the repo of a clone, or site-packages. FreeHand may never edit code the host runs.
SERVER_DIR = PACKAGE.parent
OUTPUT_CAP = 20_000
LINE_LIMIT = 16 * 1024 * 1024  # tool_end events carry whole tool results

# Hooks and instructions in the home apply to every project, so a task run gets them read-only. None means a folder.
HOME_LOCKED: dict[str, str | None] = {"config.json": "{}\n", "AGENTS.md": "", "skills": None, "commands": None}

server = MCPServer("freehand")


def env_files(project: Path) -> list[str]:
    found: list[str] = []
    for folder, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs
                   if d not in (".git", "node_modules", ".venv") and not Path(folder, d).is_junction()]
        for file in files:
            name = file.lower()
            if (name == ".env" or name.startswith(".env.")) and not name.endswith((".example", ".sample", ".template")):
                found.append(Path(folder, file).relative_to(project).as_posix())
    return sorted(found)


def protected_mounts(project: Path) -> list[str]:
    # Docker follows a junction on the Windows side, so one pointing elsewhere would mount that folder.
    return [p for p in PROTECTED
            if (project / p).exists() and Path(os.path.realpath(project / p)).is_relative_to(project)]


def snapshot(project: Path) -> dict[str, str]:
    """Content hashes of everything in the project that the host might execute."""
    seen: dict[str, str] = {}

    def visit(path: Path) -> None:
        key = path.relative_to(project).as_posix()
        try:
            if path.is_symlink() or path.is_junction():
                seen[key] = "link:" + os.readlink(path)
            elif path.is_dir():
                for child in path.iterdir():
                    visit(child)
            elif path.is_file() and not (key.startswith(".git/hooks/") and key.endswith(".sample")):
                seen[key] = hashlib.sha256(path.read_bytes()).hexdigest()
            elif os.path.lexists(path) and not path.is_file():
                seen[key] = "special"
        except OSError:
            seen[key] = "unreadable"

    for rel in PROTECTED:
        visit(project / rel)
    if (project / ".git").is_file():  # a `gitdir:` pointer can redirect git to planted hooks
        visit(project / ".git")
    return seen


def changed_warnings(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return [f"{path} was created or changed by this run; review it before using the project on your computer"
            for path, digest in sorted(after.items()) if before.get(path) != digest]


@dataclass(frozen=True)
class Launch:
    project: Path
    name: str
    argv: list[str]


def config_path() -> Path:
    return data_dir() / "config.json"


def load_config() -> dict[str, Any]:
    path = config_path()
    return dict(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else {}


def save_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def allowed_roots() -> list[str]:
    listed = os.environ.get("FREEHAND_MCP_ROOTS")
    return [r for r in (listed.split(os.pathsep) if listed else load_config().get("roots", [])) if r]


def home_dir() -> Path:
    """Sign-in, settings and sessions. Outside every project root."""
    return Path(os.path.realpath(os.environ.get("FREEHAND_MCP_HOME") or data_dir() / "home"))


@functools.cache
def _engine() -> str:
    """What kind of Docker this is. Only a successful answer is kept."""
    try:
        info = subprocess.run(["docker", "info", "--format", "{{.OperatingSystem}} {{.SecurityOptions}}"],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        raise Refused(Refusal.NO_DOCKER) from None
    except subprocess.TimeoutExpired:
        raise Refused(Refusal.DAEMON_DOWN) from None
    if info.returncode != 0:
        raise Refused(Refusal.DAEMON_DOWN)
    return info.stdout


def container_user() -> str:
    """uid:gid to run as, so files written on Linux stay yours.

    Empty elsewhere: Docker Desktop and rootless Docker already hand the files to you.
    """
    if sys.platform != "linux":
        return ""
    engine = _engine()
    if "Docker Desktop" in engine or "rootless" in engine:
        return ""
    return f"{os.getuid()}:{os.getgid()}"


def prepare(folder: str, args: list[str], tty: bool = False, lock_home: bool = False) -> Launch:
    roots = allowed_roots()
    if not roots:
        raise Refused(Refusal.NO_ROOTS)
    home = home_dir()
    project = resolve_project(folder, roots, SERVER_DIR)
    for root in (Path(os.path.realpath(r)) for r in roots):
        if home.is_relative_to(root) or root.is_relative_to(home):
            raise Refused(Refusal.HOME_IN_ROOT, str(home))
    home.mkdir(parents=True, exist_ok=True)
    empty = home.with_name(home.name + "-empty")  # beside the home, so the container cannot write to it
    empty.write_bytes(b"")
    if lock_home:
        for rel, initial in HOME_LOCKED.items():
            if initial is None:
                (home / rel).mkdir(exist_ok=True)
            elif not (home / rel).exists():
                (home / rel).write_text(initial, encoding="utf-8")
    name = f"freehand-mcp-{uuid.uuid4().hex[:12]}"
    argv = docker_argv(project=project, home=home, name=name, image=IMAGE, args=args, empty_file=empty, tty=tty,
                       home_readonly=list(HOME_LOCKED) if lock_home else [],
                       protected=protected_mounts(project), env_files=env_files(project),
                       user=container_user(), crlf=sys.platform == "win32")
    return Launch(project, name, argv)


def docker_failure(stderr: str) -> Refused | None:
    text = stderr.lower()
    if any(s in text for s in ("cannot connect to the docker daemon", "failed to connect to the docker api",
                               "error during connect", "permission denied while trying to connect")):
        return Refused(Refusal.DAEMON_DOWN)
    if "no such image" in text:
        return Refused(Refusal.NO_IMAGE, IMAGE)
    return None


@dataclass(frozen=True)
class Outcome:
    exit_code: int | None  # None: stopped at the timeout
    stderr: str
    warnings: list[str]


async def in_container(launch: Launch, stdin: bytes, on_line: Callable[[str], Awaitable[None]],
                       timeout_s: float) -> Outcome:
    before = snapshot(launch.project)
    try:
        proc = await asyncio.create_subprocess_exec(
            *launch.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, limit=LINE_LIMIT)
    except FileNotFoundError:
        raise Refused(Refusal.NO_DOCKER) from None
    assert proc.stdin and proc.stdout and proc.stderr  # all three were asked for as pipes above
    to_child, from_child, errors = proc.stdin, proc.stdout, proc.stderr
    tail: deque[str] = deque(maxlen=30)

    async def feed() -> None:
        with suppress(BrokenPipeError, ConnectionResetError):
            to_child.write(stdin)
            await to_child.drain()
        to_child.close()

    async def read_out() -> None:
        async for line in from_child:
            await on_line(line.decode("utf-8", "replace"))

    async def read_err() -> None:
        async for line in errors:
            tail.append(line.decode("utf-8", "replace").rstrip()[:2000])

    timed_out = False
    try:
        async with asyncio.timeout(timeout_s):
            await asyncio.gather(feed(), read_out(), read_err(), proc.wait())
    except TimeoutError:
        timed_out = True
    finally:
        if proc.returncode is None:
            # Blocking on purpose: an await here would itself be cancelled along with the MCP request.
            with suppress(subprocess.TimeoutExpired):
                for verb in ("kill", "wait"):  # kill returns before the container has exited
                    subprocess.run(["docker", verb, launch.name], stdin=subprocess.DEVNULL, capture_output=True,
                                   timeout=30)
            with suppress(ProcessLookupError):
                proc.kill()
        warnings = changed_warnings(before, snapshot(launch.project))
        for warning in warnings:  # still recorded when a cancelled call has no result to carry it
            print(f"{launch.project}: {warning}", file=sys.stderr)
    return Outcome(None if timed_out else proc.returncode, "\n".join(tail), warnings)


@server.prompt(name="freehand_mode", description="FreeHand does the code work; you brief it and check it")
def freehand_mode(task: str = "") -> str:
    return (PACKAGE / "mode.md").read_text(encoding="utf-8") + f"\nFirst task: {task}\n"


@server.tool()
async def freehand_run(
    folder: str,
    task: str,
    ctx: Context,
    session: str | None = None,
    continue_last: bool = False,
    model: str | None = None,
    effort: Effort | None = None,
    provider: str | None = None,
    timeout_s: Annotated[int, Field(ge=30, le=14400)] = 1800,
) -> dict[str, Any]:
    """Run the FreeHand coding agent on a task inside one project folder (sandboxed in Docker).

    It can edit files there and run commands. Pass session (from an earlier result) or continue_last to follow up.
    """
    result = RunResult()

    async def on_line(line: str) -> None:
        turn = result.feed(line)
        if turn is not None:
            await ctx.report_progress(turn, message=f"model call {turn}")

    try:
        if not task.strip():
            raise Refused(Refusal.EMPTY_TASK)
        args = freehand_args(Request(session, continue_last, model or load_config().get("model"), effort, provider))
        outcome = await in_container(prepare(folder, args, lock_home=True), task.encode(), on_line, timeout_s)
        if result.session is None and outcome.exit_code and (failure := docker_failure(outcome.stderr)):
            raise failure
    except Refused as refused:
        raise ToolError(str(refused)) from None
    failed = outcome.exit_code != 0
    status = "timeout" if outcome.exit_code is None else result.status or ("error" if failed else None)
    reply: dict[str, Any] = {
        "session": result.session, "status": status, "summary": result.summary, "model": result.model,
        "usage": result.usage, "exit_code": outcome.exit_code, "warnings": outcome.warnings,
    }
    if failed:
        reply["stderr"] = outcome.stderr
    return reply


@server.tool()
async def freehand_command(folder: str, command: Command, args: list[str] | None = None) -> dict[str, Any]:
    """Run a FreeHand subcommand (sessions, models, skills, mcp, doctor, ...) for one project folder."""
    chunks: list[str] = []
    size = 0

    async def on_line(line: str) -> None:
        nonlocal size
        if size <= OUTPUT_CAP:
            chunks.append(line)
            size += len(line)

    try:
        outcome = await in_container(prepare(folder, [command.value, *(args or [])]), b"", on_line, 300)
        if outcome.exit_code and not chunks and (failure := docker_failure(outcome.stderr)):
            raise failure
    except Refused as refused:
        raise ToolError(str(refused)) from None
    output = "".join(chunks)
    if len(output) > OUTPUT_CAP:
        output = output[:OUTPUT_CAP] + "\n[output truncated]"
    reply: dict[str, Any] = {"output": output, "exit_code": outcome.exit_code, "warnings": outcome.warnings}
    if outcome.exit_code != 0:
        reply["stderr"] = outcome.stderr
    return reply


def terminal(folder: str, args: list[str]) -> int:
    """Interactive FreeHand in the same sandbox: the TUI, /undo, folder trust, `login <provider>`."""
    try:
        launch = prepare(folder, args, tty=True)
    except Refused as refused:
        print(refused, file=sys.stderr)
        return 2
    before = snapshot(launch.project)
    try:
        return subprocess.run(launch.argv).returncode
    finally:
        for warning in changed_warnings(before, snapshot(launch.project)):
            print(f"warning: {warning}", file=sys.stderr)


def main() -> None:
    server.run()
