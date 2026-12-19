# Decisions
Brief: Claude Code on Windows hands coding tasks to FreeHand (Linux only, runs commands without asking, sends file
contents to a third-party model). It must edit real projects and keep sessions; folders that may not be shared must never be reachable.

| Choice | Picked | Why | Runner-up | Score | Date |
|---|---|---|---|---|---|
| What to build | MCP server | asked for; a shell launcher was advised first | launcher + skill | unscored | 2026-12-19 |
| Where it runs | Docker container per call, one folder mounted | FreeHand has no sandbox | WSL directly | 0.74 | 2026-12-19 |
| How it is driven | CLI `-p --json` | public, versioned output | ACP | 0.82 | 2026-12-19 |
| Tools | `freehand_run` + `freehand_command` | every command without per-command code | one per command | 0.46 | 2026-12-19 |
| SDK | MCP Python SDK | Claude Code CLI needs a stdio server; the Agent SDK's tools live inside its own program | Agent SDK | unscored | 2026-12-19 |
| Allowed folders | none until `install.py --roots` | the code goes to a third party, so the person names them | a built-in default | unscored | 2026-12-19 |
| Every agent | MCP server, one `mode.md`, `install.py` | `SKILL.md` and MCP prompts are read by all of them | a copy per agent | unscored | 2026-12-19 |
