"""For clones: agents registered with this file keep working. The server is in freehand_mcp/.

    python server.py                              the MCP server
    python server.py terminal <folder> [args...]  FreeHand's own screen
"""
import sys

from freehand_mcp.cli import main

sys.exit(main(sys.argv[1:] or ["serve"]))
