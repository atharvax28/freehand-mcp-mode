# freehand-mcp-mode

Use Microsoft's [FreeHand](https://github.com/microsoft/FreeHand) coding agent from Claude Code, Codex, Antigravity,
Grok, opencode, Cursor, Gemini CLI or Claude Desktop, through one local MCP server, with a "FreeHand mode" in which
your agent briefs FreeHand and checks its work.

FreeHand runs commands without asking, so this server runs it in a Docker container that sees only the one project
folder you name.

An independent project, not affiliated with or endorsed by Microsoft. FreeHand is downloaded when you build the image.

## Set up

Needs Docker, Python 3.12+ and a ChatGPT plan (or a FreeHand-supported API key). Built and tested on Windows.

```
pip install mcp==2.3.0
docker build -t freehand-mcp:e4bfb39 .
python login.py                               # ChatGPT sign-in, in your browser
python install.py --roots ~/projects          # registers every agent it finds
```

`--roots` lists the folders whose sub-folders FreeHand may work in. `--model` sets the model for calls that name none.
Run `install.py` again after adding an agent or moving this folder, then restart the agent.

## Use

| Agent | Start the mode |
|---|---|
| Claude Code | `/freehand:mode <task>` |
| Codex | `$freehand-mode <task>` |
| Antigravity, Grok, opencode, Cursor, Gemini CLI | ask for "FreeHand mode" (the `freehand-mode` skill) |
| Claude Desktop, other MCP clients | the `freehand_mode` prompt, or just ask it to use `freehand_run` |

Tools: `freehand_run(folder, task, session, continue_last, model, effort, provider, timeout_s)` and
`freehand_command(folder, command, args)` for sessions, models, skills, its own MCP servers, traces and stats.
`python server.py terminal <folder>` opens FreeHand's own interface in the same container.

## What protects your machine

- Only the named folder is mounted, and it must be strictly inside an allowed root.
- `.env` files read as empty. `.git` settings and hooks, `.claude`, `.vscode` and `.mcp.json` are read-only where they
  exist, and new or changed ones are reported.
- A task run cannot change FreeHand's hooks, settings or skills.
- A run past its time limit is killed.

## What does not

- FreeHand can read its own sign-in token and reach the network. Do not run it on code you do not trust.
- File contents go to the model provider. Keep folders you may not share out of `--roots`.
- Whatever it writes runs with your rights once you run it. Review the diff.
- Nested repositories and package scripts are not watched.

## Checks

```
python -m pytest -q
python e2e.py          # real runs: needs Docker up and the sign-in, uses plan usage
python agent_check.py  # a Claude agent drives the server (pip install -r requirements-dev.txt in a venv)
python bench/bench.py  # FreeHand, Codex and Claude Code on three tasks with hidden tests
```

In one run of those three small tasks, every setup passed every hidden test. Claude Code took 579 s and about 2.4M
input tokens alone, and 232 s and 0.35M when it handed the work to FreeHand. Small tasks, one run each: not a quality
comparison.

`check_update.py` prints a notice when FreeHand has a newer release. It can be run from a session-start hook.
