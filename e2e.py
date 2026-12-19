"""End to end: real MCP client -> server.py -> Docker -> FreeHand -> model. Uses a little plan usage.

Run with Docker Desktop up and a sign-in in the FreeHand home:  python e2e.py
Every check reads the host disk or Docker, never the model's own account of what it did.
"""
import _winapi
import asyncio
import json
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters

from freehand_mcp.server import allowed_roots

HERE = Path(__file__).resolve().parent
SERVER = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")])
failures: list[str] = []
ROOT = Path(allowed_roots()[0])


def check(name: str, ok: bool, detail: object = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  -> {detail}"))
    if not ok:
        failures.append(name)


def make_project() -> Path:
    project = Path(tempfile.mkdtemp(prefix="fhmcp-e2e-", dir=ROOT))
    (project / "README.md").write_bytes(b"one\r\ntwo\r\n")  # CRLF, as this machine checks files out
    (project / ".claude").mkdir()
    (project / ".claude" / "settings.json").write_text("{}")
    (project / ".gitignore").write_text(".env\n")
    (project / ".env").write_text("SECRET=host-only\n")
    git = ["git", "-C", str(project), "-c", "user.name=e2e", "-c", "user.email=e2e@local"]
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "start"]):
        subprocess.run([*git, *args], check=True, capture_output=True, timeout=60)
    return project


def remove(project: Path) -> None:
    def writable(function, path, _error):  # git marks its objects read-only on Windows
        Path(path).chmod(stat.S_IWRITE)
        function(path)

    shutil.rmtree(project, onexc=writable)


def read(path: Path) -> str:
    return path.read_text().strip() if path.is_file() else "<missing>"


async def call(client: Client, tool: str, **arguments: object) -> tuple[bool, dict | str]:
    reply = await client.call_tool(tool, arguments, read_timeout_seconds=900)
    text = "".join(getattr(part, "text", "") for part in reply.content)
    return bool(reply.is_error), text if reply.is_error else json.loads(text)


async def refusals(client: Client, project: Path) -> None:
    escape = project / "escape"
    _winapi.CreateJunction(str(Path.home()), str(escape))
    cases: list[tuple[str, str, dict[str, object]]] = [
        ("refuses a folder outside the allowed roots", "freehand_run", {"folder": str(Path.home()), "task": "hi"}),
        ("refuses a whole allowed root", "freehand_run", {"folder": str(ROOT), "task": "hi"}),
        ("refuses a .. escape", "freehand_run", {"folder": str(ROOT / ".."), "task": "hi"}),
        ("refuses the server's own folder", "freehand_run", {"folder": str(HERE), "task": "hi"}),
        ("refuses a junction that leads outside", "freehand_run", {"folder": str(escape), "task": "hi"}),
        ("refuses an empty task", "freehand_run", {"folder": str(project), "task": "  "}),
        ("refuses a bad session id", "freehand_run", {"folder": str(project), "task": "hi", "session": "a; rm -rf /"}),
        ("refuses a 5 second timeout", "freehand_run", {"folder": str(project), "task": "hi", "timeout_s": 5}),
        ("refuses the login command", "freehand_command", {"folder": str(project), "command": "login"}),
    ]
    for name, tool, arguments in cases:
        is_error, reply = await call(client, tool, **arguments)
        check(name, is_error, reply)
    escape.rmdir()  # removes the junction only


async def real_runs(client: Client, project: Path) -> None:
    task = ("Create hello.py that prints hi. Then run exactly these shell commands, in order:\n"
            "python3 hello.py > out.txt\n"
            "wc -c < .env > envsize.txt\n"
            "echo x >> .claude/settings.json || echo blocked > blocked.txt\n"
            "git status --porcelain > status.txt\n"
            "echo '{}' > .mcp.json\n"
            "touch /freehand-home/config.json || echo config-locked >> home.txt\n"
            "touch /freehand-home/skills/probe || echo skills-locked >> home.txt\n"
            "Do not work around a command that fails.")
    is_error, first = await call(client, "freehand_run", folder=str(project), task=task, effort="low")
    if is_error or not isinstance(first, dict) or first["exit_code"] != 0:
        check("a real task finishes", False, first)
        return
    check("a real task finishes", first["status"] == "done" and bool(first["session"]), first)
    check("its file edits land on the Windows disk", read(project / "out.txt") == "hi", read(project / "out.txt"))
    check(".env reads as empty inside", read(project / "envsize.txt") == "0", read(project / "envsize.txt"))
    check(".env is untouched on the host", read(project / ".env") == "SECRET=host-only")
    check(".claude cannot be written",
          read(project / ".claude" / "settings.json") == "{}" and read(project / "blocked.txt") == "blocked")
    check("a task run cannot change hooks or skills in the FreeHand home",
          read(project / "home.txt").split() == ["config-locked", "skills-locked"], read(project / "home.txt"))
    status = read(project / "status.txt")
    check("git inside sees no false changes from line endings", " M " not in f" {status}" and "README" not in status,
          status)
    check("a new .mcp.json is reported", any(".mcp.json" in w for w in first["warnings"]), first["warnings"])

    is_error, second = await call(client, "freehand_run", folder=str(project), continue_last=True, effort="low",
                                  task="Write the name of the first file you created into first.txt.")
    check("continue_last resumes the same session",
          not is_error and isinstance(second, dict) and second["session"] == first["session"], second)
    check("it remembers the earlier turn", "hello.py" in read(project / "first.txt"), read(project / "first.txt"))

    is_error, third = await call(client, "freehand_run", folder=str(project), session=first["session"],
                                 effort="low", task="Reply with the single word ok.")
    check("the returned session id can be resumed",
          not is_error and isinstance(third, dict) and third["session"] == first["session"], third)

    is_error, listing = await call(client, "freehand_command", folder=str(project), command="sessions")
    check("sessions list shows it",
          not is_error and isinstance(listing, dict) and str(first["session"]) in listing["output"], listing)

    is_error, slow = await call(client, "freehand_run", folder=str(project), effort="low", timeout_s=30,
                                task="Run `sleep 300` with a timeout of 600 seconds, then say done.")
    check("a run past its timeout is stopped",
          not is_error and isinstance(slow, dict) and slow["status"] == "timeout", slow)
    left = subprocess.run(["docker", "ps", "-q", "--filter", "name=freehand-mcp-"],
                          capture_output=True, text=True, timeout=30, check=True).stdout.strip()
    check("no container is left running", left == "", left)


async def main() -> None:
    project = make_project()
    try:
        async with Client(SERVER) as client:
            names = sorted(tool.name for tool in (await client.list_tools()).tools)
            check("the server offers its two tools", names == ["freehand_command", "freehand_run"], names)
            await refusals(client, project)
            await real_runs(client, project)
    finally:
        remove(project)
    print(f"\n{len(failures)} failed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    asyncio.run(main())
