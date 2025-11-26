from google.adk.tools.mcp_tool import MCPToolset, StreamableHTTPConnectionParams
from config import config


class ToolFactory:
    """
    Factory class to generate specific toolsets.
    Abstracts away the connection logic to the Verizon MCP server.
    """

    @staticmethod
    def get_customer_tools():
        """Returns tools related to Subscriber/MDN lookups."""
        return MCPToolset(
            connection_params=StreamableHTTPConnectionParams(url=config.MCP_URL),
            # Explicitly filtering to reduce noise in context window
            tool_names=["networkgenie_mdn_tools", "subscriber_status_v2"],
        )

    @staticmethod
    def get_network_tools():
        """Returns tools related to Site/gNodeB/Tower lookups."""
        return MCPToolset(
            connection_params=StreamableHTTPConnectionParams(url=config.MCP_URL),
            tool_names=["networkgenie_site_tools", "erics_topology_lookup"],
        )

    @staticmethod
    def get_all_tools():
        """Fallback for monolithic implementations."""
        return MCPToolset(
            connection_params=StreamableHTTPConnectionParams(url=config.MCP_URL)
        )
