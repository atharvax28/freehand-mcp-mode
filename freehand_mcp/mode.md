# FreeHand mode

On until the person says "stop freehand mode". **FreeHand does the code work; you brief it, check it and report.** Answer questions that need no code change yourself. With no task, say the mode is on and wait.

The tools are `freehand_run` and `freehand_command` from the `freehand` MCP server.

## Start, once
Run `docker info`. If it fails, start Docker (ask for approval if your sandbox needs it) and wait until it answers. If you started it, stop it when the work is finished or the mode ends.

## Each task
1. **Folder.** The project root, inside the folders allowed at install. If the project is elsewhere, say the mode cannot reach it and ask. Code you are not allowed to send to a third-party model stays out of FreeHand, including anything quoted from it.
2. **Baseline.** Run `git status`, so you can tell FreeHand's changes from work that was already there.
3. **Brief.** `freehand_run(folder, task, effort="high")`. FreeHand sees only the folder and your task, not your rule files or this conversation. Give it the goal, the files or area, the project rules that apply, the work to leave alone, and the command that proves it is done. Ask it for tests of the edge cases; left alone it writes few.
   The container has Python 3.12, pytest, Node and npm. Anything it installs is gone after the call, so for other toolchains you run the proof on the host.
4. **Check.** Read each `warnings` entry and the file it names before running git or project code. Then read the diff and the new files, and run the proof command yourself. The summary is a claim; the diff and your own run are the evidence. Without a shell, say what you could not verify.
5. **Fix.** Call again with `session`, quoting the failure. A run stops at 1800 s; pass `timeout_s` for longer work. After two failed follow-ups, do it yourself and say so.
6. **Report** what changed, what you ran and its result, and what is still unverified.

FreeHand cannot read `.env` values, change `.git` settings or hooks, write an existing `.claude`, `.vscode` or `.mcp.json`, push, or use git credentials. Do those steps yourself, asking first where you normally would.
