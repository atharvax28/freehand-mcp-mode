"""Does a real Claude agent drive the server? Uses a little Claude and ChatGPT plan usage.

    .venv\\Scripts\\python agent_check.py     (Docker Desktop up, FreeHand signed in)

The agent gets no built-in tools, so the only way it can create the file is through FreeHand.
"""
import asyncio
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, ToolUseBlock, query

HERE = Path(__file__).resolve().parent
# The install Claude Code will launch the server with, not this venv.
PYTHON = str(Path(sys.base_prefix) / "python.exe")
TOOL = "mcp__freehand__freehand_run"


async def main() -> int:
    project = Path(tempfile.mkdtemp(prefix="fhmcp-agent-", dir=json.loads((Path(os.environ["LOCALAPPDATA"]) / "freehand-mcp" / "config.json").read_text())["roots"][0]))
    options = ClaudeAgentOptions(
        mcp_servers={"freehand": {"type": "stdio", "command": PYTHON, "args": [str(HERE / "server.py")]}},
        strict_mcp_config=True,
        setting_sources=[],
        tools=[],
        allowed_tools=[TOOL],
        model="haiku",
        max_turns=4,
        cwd=str(project),
    )
    prompt = (f"Use the freehand_run tool on the folder {project} with effort low. Task for it: create proof.txt "
              "containing exactly 42. Then reply with the session id it returned.")
    used: list[str] = []
    result = None
    try:
        async with asyncio.timeout(600):
            async for message in query(prompt=prompt, options=options):
                if isinstance(message, AssistantMessage):
                    used += [block.name for block in message.content if isinstance(block, ToolUseBlock)]
                elif isinstance(message, ResultMessage):
                    result = message
        proof = project / "proof.txt"
        content = proof.read_text().strip() if proof.is_file() else "<missing>"
    finally:
        shutil.rmtree(project)
    ok = TOOL in used and content == "42" and result is not None and not result.is_error
    print(f"tools used: {used}\nproof.txt: {content}\nagent said: {result.result if result else None}")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
