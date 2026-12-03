from mcp.server.fastmcp import FastMCP

from tools.epav.arch_ingest import register_arch_ingest_tool
from tools.epav.change_request import register_change_request_tools
from tools.epav.design_ingest import register_design_ingest_tool
from tools.epav.task_loader import register_task_loader_tool
from tools.epav.project_rules import register_project_rules_tool
from tools.epav.package_resolver import register_package_resolver_tool
from tools.epav.platform import register_platform_tool


def register_epav_tools(mcp: FastMCP) -> None:
    """Register Day 0 + Day 1 EPAV tools onto the MCP server."""
    register_arch_ingest_tool(mcp)
    register_task_loader_tool(mcp)
    register_project_rules_tool(mcp)
    register_package_resolver_tool(mcp)
    register_design_ingest_tool(mcp)
    register_change_request_tools(mcp)
    register_platform_tool(mcp)
