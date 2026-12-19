<p align="center">
  <img src="docs/hero.svg" width="880" alt="freehand-mcp-mode: your coding agent gives the task, FreeHand writes the code inside Docker">
</p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-ffb24d?style=for-the-badge&labelColor=05060a">
  <img alt="MCP server" src="https://img.shields.io/badge/MCP-local_stdio-ffb24d?style=for-the-badge&labelColor=05060a">
  <img alt="Runs in Docker" src="https://img.shields.io/badge/sandbox-Docker-ffb24d?style=for-the-badge&labelColor=05060a">
  <img alt="Tested on Windows" src="https://img.shields.io/badge/tested_on-Windows-ffb24d?style=for-the-badge&labelColor=05060a">
</p>

<h3 align="center">Your AI agent hands coding tasks to FreeHand, which works inside a Docker container.</h3>

Microsoft's [FreeHand](https://github.com/microsoft/FreeHand) is a coding agent with one tool, `bash`, and it runs
commands without asking. This MCP server runs it in a container that gets **one project folder** of yours. Claude Code,
Codex and other agents can then send it tasks and check what it did.

## How it works

<p align="center">
  <img src="docs/architecture.svg" width="880" alt="Your agent sends a task to the freehand server, which runs FreeHand in a Docker container with one project folder. File contents go to the model provider, and your agent reads the diff.">
</p>

## Speed and tokens

Three small coding tasks with hidden tests. Every setup passed all 94 tests.

```text
TIME (seconds)
Claude Code alone         ████████████████████  579
Codex                     █████████████         371
Claude Code + FreeHand    ████████              232
FreeHand alone            ██████                185

CLAUDE INPUT TOKENS
Claude Code alone         ████████████████████  2.4M
Claude Code + FreeHand    ███                   0.35M
```

Each setup ran each task once. The tasks were too easy to compare code quality, so read these numbers as speed and
token use only. Claude Code ran with the author's own plugins loaded. `python bench/bench.py` runs the same tasks on
your computer.

## Set up

```bash
git clone https://github.com/atharvax28/freehand-mcp-mode && cd freehand-mcp-mode
pip install mcp==2.3.0 && docker build -t freehand-mcp:e4bfb39 .
python login.py                        # ChatGPT sign-in in your browser
python install.py --roots ~/projects   # finds your agents and sets each one up
```

FreeHand may only work in sub-folders of the folders you list in `--roots`. `--model` picks a default model.

## Use it

| Your agent | How to start | What was checked |
|---|---|---|
| Claude Code | `/freehand:mode <task>` | a real coding task |
| Codex | `$freehand-mode <task>` | a real coding task |
| opencode | ask for FreeHand mode | a real tool call |
| Antigravity | ask for FreeHand mode | set up, asks permission on first use |
| Grok | ask for FreeHand mode | connects and lists both tools |
| Cursor, Claude Desktop, Gemini CLI | the skill or the `freehand_mode` prompt | not tested |

There are two tools. `freehand_run` gives FreeHand a task in a session you can resume. `freehand_command` handles
sessions, models, skills, MCP servers, traces and stats. `python server.py terminal <folder>` opens FreeHand's own
screen.

## What the container protects

**Blocked**

- FreeHand sees none of your other folders, including ones reached through a Windows junction.
- Your `.env` files read as empty.
- It cannot edit existing git hooks, `.claude`, `.vscode` or `.mcp.json`. The server reports new ones.
- A task cannot add hooks or skills that would apply to your next project.
- The server kills the container when a run passes its time limit.

**Not blocked**

- FreeHand can read its own sign-in token and reach the internet. Do not run it on code you do not trust.
- It can read and change its saved sessions, including those from your other projects.
- File contents go to the model provider. Keep private folders out of `--roots`.
- Code it writes runs with your rights once you run it. Read the diff.
- The server does not watch nested repositories or package scripts.

## Run the checks

```bash
python -m pytest -q    # quick
python e2e.py          # real FreeHand runs that try to get out of the container (Docker up, uses your plan)
python agent_check.py  # a Claude agent drives the server (requirements-dev.txt, in a venv)
```

`check_update.py` tells you when FreeHand publishes a new release. It never upgrades on its own.

---

<sub>MIT license. An independent project, not affiliated with or endorsed by Microsoft, OpenAI or Anthropic. The image
build downloads FreeHand.</sub>
