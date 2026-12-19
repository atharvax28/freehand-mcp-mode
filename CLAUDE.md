# freehand-mcp-mode

Local stdio MCP server: any agent -> FreeHand in a Docker container that sees one project folder. See README.md.

## Hard constraints
- Only folders strictly inside an allowed root are mounted. Never add a root holding code that may not reach a
  third-party model.
- The FreeHand home (`<local app data>/freehand-mcp/home`) holds a sign-in token: never print, copy or commit it.
- `core.py` stays free of subprocess and MCP imports.

## Commands
- Image: `docker build -t freehand-mcp:e4bfb39 .`
- Unit tests: `python -m pytest -q`
- Types: `uvx --python 3.12 mypy@latest --python-executable <python> --strict core.py server.py install.py`
- Real checks (Docker up, plan usage): `python e2e.py`, `agent_check.py` (in `.venv`), `python bench/bench.py`

## Change together
- `IMAGE` in `server.py`, the commit and `freehand.version` in `Dockerfile`, the tag above and in README.md.
- `mode.md` is the only copy of the mode. Run `python install.py` after editing it.

## Hazards
- FreeHand's `result` event puts a folder path in `session`; the id comes only from the `session` event.
- Codex stops a tool call after 60 s unless `tool_timeout_sec` is set.
- `.venv` is only for the Claude Agent SDK check. Keep the SDK out of the global Python.
