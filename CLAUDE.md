# freehand-mcp-mode

Local stdio MCP server: any agent -> FreeHand in a Docker container that sees one project folder. See README.md.
The program is `freehand_mcp/`. `server.py` and `check_update.py` at the root only forward to it, because agents and
hooks on a clone are registered with those paths.

## Hard constraints
- Only folders strictly inside an allowed root are mounted. Never add a root holding code that may not reach a
  third-party model.
- The FreeHand home (`<local app data>/freehand-mcp/home`, or `~/.local/share/freehand-mcp/home`) holds a sign-in
  token: never print, copy or commit it.
- `core.py` stays free of subprocess and MCP imports.

## Commands
- Image: `docker build -t ghcr.io/atharvax28/freehand-mcp-mode:<version> freehand_mcp`
- Unit tests: `uv run --with pytest python -m pytest -q`
- Types: `uvx --python 3.12 mypy@latest --python-executable <python> --strict freehand_mcp`
- Real checks (Docker up, plan usage): `python e2e.py`, `agent_check.py`, `python bench/bench.py`

## Change together
- A change to `freehand_mcp/Dockerfile` needs a new `__version__` in `freehand_mcp/__init__.py`: it is the image tag,
  and a machine that has a tag does not fetch it again.
- The FreeHand commit and `freehand.version` in the Dockerfile move together.
- `freehand_mcp/mode.md` is the only copy of the mode. Run `freehand-mcp-mode setup` (or `python -m freehand_mcp setup`)
  after editing it.

## Hazards
- FreeHand's `result` event puts a folder path in `session`; the id comes only from the `session` event.
- Codex stops a tool call after 60 s unless `tool_timeout_sec` is set.
- On Linux the container runs as the host user, so it cannot `apt-get install`.
