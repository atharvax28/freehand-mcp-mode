import json
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from freehand_mcp import server
from freehand_mcp.core import (Effort, Refusal, Refused, Request, RunResult, container_path, docker_argv,
                               freehand_args, resolve_project)
from freehand_mcp.server import changed_warnings, env_files, snapshot


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    for rel in ("root/app", "root/mcp/sub", "root/a,b", "outside"):
        (tmp_path / rel).mkdir(parents=True)
    return tmp_path


def resolve(tree: Path, folder: str) -> Path:
    return resolve_project(str(tree / folder), [tree / "root"], tree / "root" / "mcp")


def test_a_folder_below_a_root_is_accepted(tree: Path) -> None:
    assert resolve(tree, "root/app").name == "app"


@pytest.mark.parametrize(("folder", "kind"), [
    ("outside", Refusal.OUTSIDE_ROOTS),
    ("root", Refusal.OUTSIDE_ROOTS),
    ("root/app/../../outside", Refusal.OUTSIDE_ROOTS),
    ("root/mcp", Refusal.SERVER_DIR),
    ("root/mcp/sub", Refusal.SERVER_DIR),
    ("root/a,b", Refusal.BAD_PATH),
    ("root/missing", Refusal.NOT_A_DIRECTORY),
])
def test_an_unsafe_folder_is_refused(tree: Path, folder: str, kind: Refusal) -> None:
    with pytest.raises(Refused) as caught:
        resolve(tree, folder)
    assert caught.value.kind == kind


def test_a_folder_containing_the_server_is_refused(tree: Path) -> None:
    with pytest.raises(Refused) as caught:
        resolve_project(str(tree / "root"), [tree], tree / "root" / "mcp")
    assert caught.value.kind == Refusal.SERVER_DIR


@pytest.mark.parametrize("request_", [Request(session="--model=x"), Request(session="a b"), Request(session=""),
                                      Request(session="abc", continue_last=True)])
def test_a_bad_session_request_is_refused(request_: Request) -> None:
    with pytest.raises(Refused):
        freehand_args(request_)


def test_options_are_passed_in_flag_equals_value_form() -> None:
    args = freehand_args(Request(session="a_1-b", model="-x", effort=Effort.HIGH))
    assert args == ["-p", "-", "--json", "--resume=a_1-b", "--model=-x", "--effort=high"]


def test_docker_mounts_protected_paths_and_env_files_read_only() -> None:
    project = PureWindowsPath(r"D:\projects\app")
    argv = docker_argv(project=project, home=PureWindowsPath(r"C:\h"), name="n", image="img", args=["-p"],
                       protected=[".git/config"], env_files=["api/.env"], empty_file=PureWindowsPath(r"C:\empty"))
    assert container_path(project) == "/w/d/projects/app"
    assert f"type=bind,source={project / '.git/config'},target=/w/d/projects/app/.git/config,readonly" in argv
    assert r"type=bind,source=C:\empty,target=/w/d/projects/app/api/.env,readonly" in argv
    assert argv[-4:] == ["-w", "/w/d/projects/app", "img", "-p"]
    assert "-t" not in argv and "--pull=never" in argv
    assert "--user" not in argv and "-e" not in argv


def test_linux_runs_as_you_and_only_windows_checkouts_get_crlf() -> None:
    project = PurePosixPath("/home/me/app")
    argv = docker_argv(project=project, home=PurePosixPath("/h"), name="n", image="img", args=[],
                       empty_file=PurePosixPath("/e"), user="1000:1000")
    assert container_path(project) == "/w/home/me/app"
    assert argv[argv.index("--user") + 1] == "1000:1000" and "HOME=/tmp" in argv
    assert "GIT_CONFIG_SYSTEM=/etc/gitconfig-windows" not in argv
    windows = docker_argv(project=project, home=project, name="n", image="img", args=[], empty_file=project, crlf=True)
    assert "GIT_CONFIG_SYSTEM=/etc/gitconfig-windows" in windows


@pytest.mark.parametrize(("platform", "engine", "expected"), [
    ("linux", "Ubuntu 24.04 [name=seccomp]", "7:8"),
    ("linux", "Docker Desktop [name=seccomp]", ""),
    ("linux", "Ubuntu 24.04 [name=rootless]", ""),
    ("darwin", "Docker Desktop []", ""),
])
def test_the_container_user_is_set_only_for_a_plain_linux_engine(monkeypatch, platform, engine, expected) -> None:
    monkeypatch.setattr(server.sys, "platform", platform)
    monkeypatch.setattr(server, "_engine", lambda: engine)
    monkeypatch.setattr(server.os, "getuid", lambda: 7, raising=False)
    monkeypatch.setattr(server.os, "getgid", lambda: 8, raising=False)
    assert server.container_user() == expected


def test_events_become_a_result_and_noise_is_ignored() -> None:
    result = RunResult()
    assert result.feed("not json") is None
    assert result.feed("[1]") is None
    assert result.feed(json.dumps({"type": "session", "schema": 1, "id": "s1"})) is None
    assert result.feed(json.dumps({"type": "model_call", "turn": 2})) == 2
    result.feed(json.dumps({"type": "result", "status": "ok", "summary": "done", "session": "/freehand-home/sessions/s1",
                            "model": "m", "usage": {"input": 3}}))
    assert result == RunResult("s1", "ok", "done", "m", {"input": 3})


def test_an_unknown_schema_is_an_error() -> None:
    with pytest.raises(Refused) as caught:
        RunResult().feed(json.dumps({"type": "session", "schema": 2, "id": "s"}))
    assert caught.value.kind == Refusal.SCHEMA


def write(root: Path, rel: str, text: str = "x") -> None:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text)


def test_env_files_are_found_but_examples_and_dependencies_are_not(tmp_path: Path) -> None:
    for rel in (".env", "api/.env.local", ".env.example", "node_modules/p/.env", ".venv/.env", "env.py"):
        write(tmp_path, rel)
    assert env_files(tmp_path) == [".env", "api/.env.local"]


def test_new_and_changed_host_executable_files_are_reported(tmp_path: Path) -> None:
    write(tmp_path, ".git/config", "a")
    write(tmp_path, ".vscode/tasks.json", "a")
    before = snapshot(tmp_path)
    write(tmp_path, ".git/config", "b")
    write(tmp_path, ".git/hooks/pre-commit")
    write(tmp_path, ".git/hooks/pre-push.sample")
    write(tmp_path, ".mcp.json")
    write(tmp_path, "src/main.py")
    warned = [w.split()[0] for w in changed_warnings(before, snapshot(tmp_path))]
    assert warned == [".git/config", ".git/hooks/pre-commit", ".mcp.json"]


def test_does_not_mount_a_protected_folder_that_is_a_link_to_elsewhere(tmp_path):
    project, outside = tmp_path / "project", tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (project / ".mcp.json").write_text("{}")
    if sys.platform == "win32":  # a junction needs no special rights there; a symlink does
        import _winapi
        _winapi.CreateJunction(str(outside), str(project / ".claude"))
    else:
        (project / ".claude").symlink_to(outside)
    assert server.protected_mounts(project) == [".mcp.json"]


def test_allowed_folders_come_from_the_saved_config_unless_the_environment_names_them(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("FREEHAND_MCP_ROOTS", raising=False)
    assert server.allowed_roots() == []
    server.save_json(server.config_path(), {"roots": ["a", "b"]})
    assert server.allowed_roots() == ["a", "b"]
    monkeypatch.setenv("FREEHAND_MCP_ROOTS", "c")
    assert server.allowed_roots() == ["c"]
