"""Same three tasks, three setups, hidden tests. One run each, so read the numbers as a smoke comparison.

    python bench/bench.py            (Docker Desktop up, FreeHand signed in; uses ChatGPT and Claude plan usage)
"""
import asyncio
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from freehand_mcp.core import data_dir  # noqa: E402  needs the path line above

RUNS = Path(json.loads((data_dir() / "config.json").read_text())["roots"][0]) / "fhbench"
SESSIONS = data_dir() / "home" / "sessions"
MODEL = "gpt-6.3-astra"
PROMPT = "Read TASK.md in the current folder and complete the task. Verify your work before you finish."

TASKS: dict[str, dict[str, str]] = {}
TESTS: dict[str, str] = {}

TASKS["split"] = {
    "TASK.md": """`split.py` has `split(total_paise: int, weights: list[int]) -> list[int]`, used to split a bill.
Users report shares that do not add up. Fix it so that:
- it returns one integer share per weight, summing exactly to total_paise
- shares are proportional to the weights; leftover paise go one each to the largest remainders, ties to the earlier index
- weight 0 always gets 0
- a negative total_paise (a refund) returns the negation of split(-total_paise, weights)
- ValueError if weights is empty, any weight is negative, or all weights are zero
- TypeError if total_paise or a weight is not an int (bool is not allowed)
""",
    "split.py": """def split(total_paise, weights):
    total_weight = sum(weights)
    return [round(total_paise * w / total_weight) for w in weights]
""",
}
TESTS["split"] = """import pytest
from split import split

@pytest.mark.parametrize("total,weights,want", [
    (100, [1, 1, 1], [34, 33, 33]), (2, [1, 1, 1], [1, 1, 0]), (101, [1, 0, 1], [51, 0, 50]),
    (-100, [1, 1, 1], [-34, -33, -33]), (10, [1, 2, 4], [1, 3, 6]), (0, [1, 2], [0, 0]),
    (10**18 + 1, [1, 1], [5 * 10**17 + 1, 5 * 10**17]), (10**20, [3, 3, 3], [33333333333333333334, 33333333333333333333, 33333333333333333333]),
    (1, [0, 0, 5], [0, 0, 1]),
])
def test_value(total, weights, want):
    assert split(total, weights) == want

@pytest.mark.parametrize("total,weights", [(1, []), (1, [-1, 2]), (1, [0, 0]), (0, [])])
def test_value_error(total, weights):
    with pytest.raises(ValueError):
        split(total, weights)

@pytest.mark.parametrize("total,weights", [(1.5, [1]), (True, [1]), (1, [True]), (1, [1.0]), ("1", [1])])
def test_type_error(total, weights):
    with pytest.raises(TypeError):
        split(total, weights)
"""

TASKS["cron"] = {
    "TASK.md": """Implement `next_run(expr: str, after: datetime) -> datetime` in `cron.py`. Standard library only.
- expr has 5 fields: minute hour day-of-month month day-of-week
- each field takes `*`, a number, `a-b`, comma lists, and steps `*/n`, `a-b/n`, `a/n` (from a to the field's maximum)
- day-of-week is 0-7, where both 0 and 7 are Sunday
- if neither day-of-month nor day-of-week starts with `*`, a day matches when either matches; otherwise both must match
- return the first matching minute strictly after `after`, with seconds and microseconds zero, keeping after's tzinfo
- ValueError for malformed expressions, out of range values, step 0 and reversed ranges
- ValueError if no date can ever match, such as 31 February
""",
}
TESTS["cron"] = """from datetime import datetime as D, timezone
import pytest
from cron import next_run

@pytest.mark.parametrize("expr,after,want", [
    ("* * * * *", D(2026,1,1,10,0,30), D(2026,1,1,10,1)),
    ("*/15 * * * *", D(2026,1,1,10,45), D(2026,1,1,11,0)),
    ("0 9 * * 1", D(2026,12,19,0,0), D(2026,12,21,9,0)),
    ("0 0 13 * 5", D(2026,2,1), D(2026,2,6)),
    ("0 0 */2 * 1", D(2026,1,1), D(2026,1,5)),
    ("0 0 * * 7", D(2026,1,1), D(2026,1,4)),
    ("0 0 * * 5-7", D(2026,1,4), D(2026,1,9)),
    ("30 2 29 2 *", D(2026,1,1), D(2028,2,29,2,30)),
    ("0 0 30 2 1", D(2026,1,1), D(2026,2,2)),
    ("5/20 * * * *", D(2026,1,1,10,0), D(2026,1,1,10,5)),
    ("5/20 * * * *", D(2026,1,1,10,45), D(2026,1,1,11,5)),
    ("0 0 1 */3 *", D(2026,2,1), D(2026,4,1)),
    ("59 23 31 12 *", D(2026,12,31,23,59), D(2027,12,31,23,59)),
    ("0 0 29 2 *", D(2096,3,1), D(2104,2,29)),
])
def test_next(expr, after, want):
    assert next_run(expr, after) == want

def test_keeps_tzinfo():
    assert next_run("* * * * *", D(2026,1,1,tzinfo=timezone.utc)).tzinfo == timezone.utc

@pytest.mark.parametrize("expr", ["* * * *", "60 * * * *", "* 24 * * *", "* * 0 * *", "* * * 13 *", "* * * * 8",
    "*/0 * * * *", "5-1 * * * *", "a * * * *", "1,,2 * * * *", "-1 * * * *", "0 0 31 2 *", "0 0 31 4,6 *",
    "1/2/3 * * * *", "1- * * * *", "+1 * * * *", "1_0 * * * *"])
def test_rejects(expr):
    with pytest.raises(ValueError):
        next_run(expr, D(2026,1,1))
"""

TASKS["calc"] = {
    "TASK.md": """Implement `evaluate(expr: str, variables: dict[str, float] | None = None) -> float` in `calc.py`.
- numbers (`3`, `3.5`, `.5`, `2.`), names taken from `variables`, parentheses, spaces
- operators + - * / % and ^ (power); * / % bind tighter than + -
- ^ is right associative and binds tighter than a unary minus on its left: -2^2 is -4, and 2^-2 is 0.25
- unary + and - can repeat: --2 is 2
- raise `CalcError` (a subclass of ValueError, defined in calc.py) for syntax errors, unknown names, division or
  modulo by zero, and results that are not finite real numbers
- never use eval, exec or ast
- very deeply nested input, such as 10,000 parentheses, must give the right answer or CalcError, never RecursionError
""",
}
TESTS["calc"] = """import pytest
from calc import evaluate, CalcError

@pytest.mark.parametrize("expr,want", [
    ("1+2*3", 7), ("(1+2)*3", 9), ("2^3^2", 512), ("-2^2", -4), ("(-2)^2", 4), ("2^-2", 0.25), ("--2", 2),
    ("+-+3", -3), (".5+2.", 2.5), ("7%3", 1), ("2 ^ 3 ^ 0", 2), ("10-2-3", 5), ("100/10/5", 2), ("-3*-3", 9),
    ("2*-3^2", -18), ("-(2)^2", -4),
])
def test_value(expr, want):
    assert evaluate(expr) == pytest.approx(want)

def test_variables():
    assert evaluate("a*b_1 + _x", {"a": 2, "b_1": 3, "_x": 1}) == 7

@pytest.mark.parametrize("expr", ["", "  ", "1+", "(1", "1)", "2 3", "x", "1/0", "1%0", "0^-1", "(-8)^(1/3)",
    "10^10000", "1..2", "1.2.3", ".", "__import__('os')", "a.b", "2(3)", "()", "1**2", "9"*400, "nan", "inf"])
def test_error(expr):
    with pytest.raises(CalcError):
        evaluate(expr)

@pytest.mark.parametrize("expr", ["(" * 10000 + "1" + ")" * 10000, "-" * 10000 + "1", "1" + "^1" * 10000])
def test_deep(expr):
    try:
        assert evaluate(expr) == pytest.approx(1)
    except CalcError:
        pass

def test_non_finite_variable():
    with pytest.raises(CalcError):
        evaluate("a", {"a": float("inf")})
"""


async def run_freehand(folder: Path) -> dict[str, object]:
    params = StdioServerParameters(command=sys.executable, args=[str(HERE.parent / "server.py")])
    async with Client(params) as client:
        reply = await client.call_tool("freehand_run", {"folder": str(folder), "task": PROMPT, "model": MODEL,
                                       "effort": "high", "timeout_s": 900}, read_timeout_seconds=960)
    text = getattr(reply.content[0], "text", "")
    if reply.is_error:
        return {"error": text}
    data = json.loads(text)
    usage = data["usage"] or {}
    return {"in": usage.get("input_tokens"), "cached": usage.get("cached_tokens"), "out": usage.get("output_tokens"),
            "error": None if data["status"] == "done" else data["status"]}


def shell(argv: list[str], folder: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900)


async def run_codex(folder: Path) -> dict[str, object]:
    done = shell([shutil.which("codex.exe") or shutil.which("codex.cmd") or "codex", "exec", "--json", "--skip-git-repo-check", "--ephemeral",
                  "-s", "workspace-write", "-m", MODEL, "-c", "model_reasoning_effort=high", PROMPT], folder)
    totals = {"in": 0, "cached": 0, "out": 0}
    for line in done.stdout.splitlines():
        if '"turn.completed"' in line:
            usage = json.loads(line)["usage"]
            totals["in"] += usage.get("input_tokens", 0)
            totals["cached"] += usage.get("cached_input_tokens", 0)
            totals["out"] += usage.get("output_tokens", 0)
    return {**totals, "error": None if done.returncode == 0 else (done.stderr or done.stdout)[-300:]}


async def claude(folder: Path, prompt: str, flags: list[str]) -> dict[str, object]:
    done = shell([shutil.which("claude") or "claude", "-p", prompt, "--output-format", "json", *flags], folder)
    try:
        data = json.loads(done.stdout)
    except ValueError:
        return {"error": (done.stderr or done.stdout)[-300:]}
    usage = data.get("usage", {})
    cached = usage.get("cache_read_input_tokens", 0)
    return {"in": usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0) + cached,
            "cached": cached, "out": usage.get("output_tokens"), "models": sorted(data.get("modelUsage", {})),
            "usd": data.get("total_cost_usd"), "error": data.get("subtype") if data.get("is_error") else None}


async def run_claude(folder: Path) -> dict[str, object]:
    return await claude(folder, PROMPT, ["--permission-mode", "acceptEdits",
                        "--allowedTools", "Bash(python:*)", "Bash(python -m pytest:*)",
                        "--disallowedTools", "mcp__freehand__freehand_run", "mcp__freehand__freehand_command"])


async def run_claude_freehand(folder: Path) -> dict[str, object]:
    # Claude only hands over: without edit and shell tools it cannot do the task itself.
    prompt = (f"Use the freehand_run tool once, with folder {folder}, model {MODEL}, effort high and this task: "
              f"'{PROMPT}' Then report its result. Do not do the task yourself.")
    before = set(SESSIONS.glob("*"))
    outcome = await claude(folder, prompt, ["--allowedTools", "mcp__freehand__freehand_run",
                           "--disallowedTools", "Bash", "PowerShell", "Edit", "Write", "NotebookEdit", "Agent"])
    # FreeHand's model is billed apart from Claude, so read its tokens from the sessions this run created.
    metas = [s / ".state" / "meta.json" for s in set(SESSIONS.glob("*")) - before]
    used = [json.loads(m.read_text(encoding="utf-8")) for m in metas if m.exists()]
    return {**outcome, "fh_in": sum(u["input_tokens"] for u in used),
            "fh_cached": sum(u["cached_tokens"] for u in used), "fh_out": sum(u["output_tokens"] for u in used)}


ARMS = {"freehand": run_freehand, "codex": run_codex, "claude-code": run_claude, "claude-freehand": run_claude_freehand}


def grade(folder: Path, task: str) -> tuple[int, int, list[str]]:
    (folder / "test_hidden.py").write_text(TESTS[task], encoding="utf-8")
    try:
        done = shell([sys.executable, "-m", "pytest", "-q", "--tb=no", "-rf", "-p", "no:cacheprovider",
                      "test_hidden.py"], folder)
    except subprocess.TimeoutExpired:
        return 0, 0, ["tests timed out"]
    passed = sum(int(n) for n in re.findall(r"(\d+) passed", done.stdout))
    failed = sum(int(n) for n in re.findall(r"(\d+) (?:failed|errors?)\b", done.stdout))
    names = [line[:110] for line in done.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))]
    return passed, passed + failed, names


async def main() -> None:
    chosen = sys.argv[1:] or list(ARMS)
    results = []
    for task, files in TASKS.items():
        for arm in chosen:
            folder = RUNS / arm / task
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
            for name, content in files.items():
                (folder / name).write_text(content, encoding="utf-8")
            start = time.perf_counter()
            try:
                outcome = await ARMS[arm](folder)
            except Exception as exc:  # noqa: BLE001  one broken arm must not lose the other results
                outcome = {"error": f"{type(exc).__name__}: {exc}"[:300]}
            seconds = round(time.perf_counter() - start)
            passed, total, failed = grade(folder, task)
            row = {"task": task, "arm": arm, "passed": passed, "total": total, "seconds": seconds, **outcome,
                   "failed": failed}
            results.append(row)
            print(json.dumps(row), flush=True)
    saved = HERE / "results.json"
    kept = [r for r in json.loads(saved.read_text(encoding="utf-8")) if r["arm"] not in chosen] if saved.exists() else []
    saved.write_text(json.dumps(kept + results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
