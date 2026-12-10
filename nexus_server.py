import logging
from mcp.server.fastmcp import FastMCP
from tools.epav import register_epav_tools

logging.basicConfig(level=logging.WARNING)


def _nexus_version() -> str:
    """nexus's own version for MCP `initialize` — without it FastMCP reports the mcp library's (measured: 1.28.0)."""
    try:
        from importlib.metadata import version
        return version("nexus-dev-toolkit")
    except Exception:
        from nexus_cli import _VERSION
        return _VERSION


mcp = FastMCP("nexus-dev-toolkit")
mcp._mcp_server.version = _nexus_version()
register_epav_tools(mcp)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
