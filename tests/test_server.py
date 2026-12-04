from mcp.server.fastmcp import FastMCP

from tools.epav import register_epav_tools


def test_epav_tools_register():
    mcp = FastMCP("test")
    register_epav_tools(mcp)
    tool_names = {t.name for t in mcp._tool_manager.list_tools()}
    assert "ingest_architecture_doc" in tool_names
    assert "load_task" in tool_names
    assert "generate_project_rules" in tool_names
    assert "resolve_package_versions" in tool_names
    assert "ingest_design_export" in tool_names
    assert "record_change_request" in tool_names and "trace_tasks" in tool_names
    assert "load_platform" in tool_names


def test_epav_tools_register_idempotent():
    mcp = FastMCP("test")
    register_epav_tools(mcp)
    register_epav_tools(mcp)
    tool_names = [t.name for t in mcp._tool_manager.list_tools()]
    assert tool_names.count("load_task") == 1


def test_initialize_reports_nexus_version_not_the_mcp_librarys():
    """Measured 2026-12-04: serverInfo.version was "1.28.0", the mcp SDK's version."""
    import nexus_server
    from nexus_cli import _VERSION
    opts = nexus_server.mcp._mcp_server.create_initialization_options()
    assert opts.server_name == "nexus-dev-toolkit" and opts.server_version == _VERSION
