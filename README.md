<p align="center">
  <img src="docs/hero.svg" width="880" alt="freehand-mcp-mode: your coding agent gives the task, FreeHand writes the code inside Docker">
</p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-4a8dff?style=for-the-badge&labelColor=0a0c11">
  <img alt="MCP server" src="https://img.shields.io/badge/MCP-local_stdio-ff4a8d?style=for-the-badge&labelColor=0a0c11">
  <img alt="Runs in Docker" src="https://img.shields.io/badge/sandbox-Docker-ff8a2a?style=for-the-badge&labelColor=0a0c11">
  <img alt="Tested on Windows" src="https://img.shields.io/badge/tested_on-Windows-3fb950?style=for-the-badge&labelColor=0a0c11">
</p>

<h3 align="center">Your AI agent hands coding tasks to FreeHand, which works inside a Docker container.</h3>

Microsoft's [FreeHand](https://github.com/microsoft/FreeHand) is a coding agent with one tool, `bash`, and no
permission prompts. That makes it quick, and it is not something to let loose on your laptop. This puts it in a
container that sees **one project folder**, and lets Claude Code, Codex and friends boss it around.

```mermaid
flowchart LR
    A["🧠 Your agent<br/>Claude · Codex · opencode · ..."] -- brief --> M["🔌 freehand MCP server"]
    M -- docker run --> F
    subgraph box ["🔒 sealed container"]
      F["✋ FreeHand"]
    end
    F <--> P["📁 one project folder"]
    F -- "result + warnings" --> M
    M -- "diff to check" --> A
```

## ⚡ The numbers

Three small coding tasks, hidden tests, **every setup passed all 94**.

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

> One run each, on tasks too easy to separate them on quality. It shows speed and token use, nothing more.
> Claude Code ran with the author's own plugins loaded. `python bench/bench.py` runs it on your machine.

## 🚀 Four commands

```bash
git clone https://github.com/atharvax28/freehand-mcp-mode && cd freehand-mcp-mode
pip install mcp==2.3.0 && docker build -t freehand-mcp:e4bfb39 .
python login.py                        # ChatGPT sign-in in your browser
python install.py --roots ~/projects   # finds your agents and sets each one up
```

`--roots` is the fence: FreeHand may only work in sub-folders of what you list. `--model` picks a default model.

## 🎛️ Say the word

| Your agent | Do this | Checked |
|---|---|---|
| Claude Code | `/freehand:mode <task>` | real coding task |
| Codex | `$freehand-mode <task>` | real coding task |
| opencode | ask for *FreeHand mode* | real tool call |
| Antigravity | ask for *FreeHand mode* | set up, asks permission on first use |
| Grok | ask for *FreeHand mode* | connects, both tools listed |
| Cursor, Claude Desktop, Gemini CLI | the skill or the `freehand_mode` prompt | not tested |

Two tools do all of it: `freehand_run` (a task, with sessions you can resume) and `freehand_command` (sessions,
models, skills, MCP servers, traces, stats). `python server.py terminal <folder>` opens FreeHand's own screen.

## 🔒 The box

**It stops this**

- 🚫 Seeing your files outside the folder you named, junction tricks included
- 🙈 Reading your `.env` files, which show up empty
- ✋ Editing existing git hooks, `.claude`, `.vscode` or `.mcp.json` (new ones are reported)
- 🧷 Planting hooks or skills that follow you into the next project
- ⏱️ Running forever: past the time limit, the container is killed

**It does not stop this**

- 🔑 FreeHand can read its own sign-in token and reach the internet, so **do not run it on code you do not trust**
- 🗂️ A run can read and change FreeHand's saved sessions, including those from your other projects
- 📤 File contents go to the model provider, so keep private folders out of `--roots`
- 👀 Code it writes runs with your rights once you run it, so **read the diff**
- 🪺 Nested repositories and package scripts are not watched

## 🧪 Kick the tyres

```bash
python -m pytest -q    # quick
python e2e.py          # real FreeHand runs that try to break the box (Docker up, uses your plan)
python agent_check.py  # a Claude agent drives the server (requirements-dev.txt, in a venv)
```

`check_update.py` tells you when FreeHand ships a new release. It never upgrades on its own.

---

<sub>MIT. An independent project, not affiliated with or endorsed by Microsoft, OpenAI or Anthropic. FreeHand is
downloaded when you build the image.</sub>
