"""Set up the freehand MCP server and FreeHand mode for every AI agent found on this machine.

    freehand-mcp-mode setup --roots <folder> [<folder> ...] [--model NAME]

Safe to run again: it replaces its own entries and keeps a .bak of each settings file it edits.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from freehand_mcp.server import config_path, save_json

HERE = Path(__file__).resolve().parent
HOME = Path.home()
# A clone registers its forwarder file, which works from any folder; an installed package is run as a module.
COMMAND = [sys.executable, "-m", "freehand_mcp", "serve"] if "site-packages" in HERE.parts else \
    [sys.executable, str(HERE.parent / "server.py")]
NAME = "freehand"
TOOL_TIMEOUT_S = 1900  # just over the server's own 1800 s default
ABOUT = ("FreeHand mode. Use only when the person asks for FreeHand mode, where FreeHand writes and runs the code "
         "while you brief it and check its work.")


def find(program: str) -> str | None:
    # Windows: a bare name can resolve to a POSIX shim that cannot be started.
    return shutil.which(f"{program}.exe") or shutil.which(f"{program}.cmd") or shutil.which(program)


def run(argv: list[str], env: dict[str, str] | None = None) -> None:
    subprocess.run(argv, check=True, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, env=env)


def edit_json(path: Path, keys: list[str], entry: dict[str, object]) -> None:
    """Put *entry* at keys/freehand, leaving everything else as it was."""
    data = json.loads(path.read_text(encoding="utf-8-sig") or "{}") if path.exists() else {}
    if path.exists():
        shutil.copyfile(path, path.with_name(path.name + ".bak"))
    node = data
    for key in keys:
        node = node.setdefault(key, {})
    node[NAME] = entry
    save_json(path, data)


def skill(folder: Path) -> None:
    body = (HERE / "mode.md").read_text(encoding="utf-8")
    target = folder / "freehand-mode" / "SKILL.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"---\nname: freehand-mode\ndescription: {ABOUT}\n---\n\n{body}", encoding="utf-8")


def claude_code(exe: str) -> None:
    # Claude Code keeps separate settings per config folder; set up the default one and the active one.
    default = HOME / ".claude"
    base = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}
    for config in dict.fromkeys([default, Path(os.environ.get("CLAUDE_CONFIG_DIR") or default)]):
        env = base if config == default else {**base, "CLAUDE_CONFIG_DIR": str(config)}
        subprocess.run([exe, "mcp", "remove", "--scope", "user", NAME], capture_output=True, timeout=120, env=env,
                       check=False)
        run([exe, "mcp", "add", "--scope", "user", NAME, "--", *COMMAND], env)
        command = config / "commands" / "freehand" / "mode.md"
        command.parent.mkdir(parents=True, exist_ok=True)
        command.write_text("---\ndescription: FreeHand mode - FreeHand writes and runs all code this session while "
                           "Claude briefs it and checks its work.\nargument-hint: \"[task]\"\n"
                           "disable-model-invocation: true\n---\n\nFirst task: $ARGUMENTS\nIf the freehand tools are "
                           "deferred, load them with ToolSearch first.\n\n"
                           + (HERE / "mode.md").read_text(encoding="utf-8"), encoding="utf-8")


def codex(exe: str) -> None:
    run([exe, "mcp", "add", NAME, "--", *COMMAND])
    config = HOME / ".codex" / "config.toml"
    text, head = config.read_text(encoding="utf-8"), f"[mcp_servers.{NAME}]\n"
    if f"{head}tool_timeout_sec" not in text:  # Codex stops a tool call after 60 s by default
        config.write_text(text.replace(head, f"{head}tool_timeout_sec = {TOOL_TIMEOUT_S}\n"), encoding="utf-8")
    skill(HOME / ".codex" / "skills")


def antigravity(exe: str) -> None:
    run([exe, "mcp", "add", NAME, *COMMAND])
    skill(HOME / ".gemini" / "skills")


def grok(exe: str) -> None:
    run([exe, "mcp", "add", NAME, *COMMAND])  # its default tool timeout is already long enough
    skill(HOME / ".grok" / "skills")


def opencode(_exe: str) -> None:
    folder = HOME / ".config" / "opencode"
    edit_json(folder / "opencode.json", ["mcp", "servers"],
              {"type": "local", "command": COMMAND, "timeout": {"execution": TOOL_TIMEOUT_S * 1000}})
    skill(folder / "skills")


def gemini_cli(_exe: str) -> None:
    edit_json(HOME / ".gemini" / "settings.json", ["mcpServers"],
              {"command": COMMAND[0], "args": COMMAND[1:], "timeout": TOOL_TIMEOUT_S * 1000})
    skill(HOME / ".gemini" / "skills")


def cursor(_exe: str) -> None:
    edit_json(HOME / ".cursor" / "mcp.json", ["mcpServers"], {"command": COMMAND[0], "args": COMMAND[1:]})
    skill(HOME / ".cursor" / "skills")


def claude_desktop(_exe: str) -> None:
    folder = Path(os.environ["APPDATA"]) / "Claude" if sys.platform == "win32" else \
        HOME / "Library" / "Application Support" / "Claude"
    edit_json(folder / "claude_desktop_config.json", ["mcpServers"], {"command": COMMAND[0], "args": COMMAND[1:]})


# name -> (program that shows it is installed, setup). The desktop app is detected by its settings folder.
AGENTS = {"claude": ("claude", claude_code), "codex": ("codex", codex), "antigravity": ("agy", antigravity),
          "grok": ("grok", grok), "opencode": ("opencode", opencode), "gemini": ("gemini", gemini_cli),
          "cursor": ("cursor", cursor), "claude-desktop": (None, claude_desktop)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--roots", nargs="+", help="folders whose sub-folders FreeHand may work in")
    parser.add_argument("--model", help="model FreeHand uses when a call names none")
    parser.add_argument("--only", nargs="+", choices=list(AGENTS), help="set up just these agents")
    args = parser.parse_args(argv)

    saved = config_path()
    config = json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else {}
    if args.roots:
        missing = [r for r in args.roots if not Path(r).is_dir()]
        if missing:
            parser.error(f"not a folder: {', '.join(missing)}")
        config["roots"] = [str(Path(r).resolve()) for r in args.roots]
    if args.model:
        config["model"] = args.model
    if not config.get("roots"):
        parser.error("name at least one folder with --roots")
    save_json(saved, config)
    print(f"allowed folders: {', '.join(config['roots'])}")

    failed = 0
    for name in args.only or AGENTS:
        program, setup = AGENTS[name]
        exe = find(program) if program else None
        desktop = Path(os.environ.get("APPDATA", HOME / "Library" / "Application Support")) / "Claude"
        if not (exe or (program is None and desktop.is_dir())):
            print(f"  {name}: not found")
            continue
        try:
            setup(exe or "")
            print(f"  {name}: set up")
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            failed += 1
            detail = getattr(error, "stderr", None) or error
            print(f"  {name}: FAILED  {str(detail).strip()[:200]}")
    return 1 if failed else 0
