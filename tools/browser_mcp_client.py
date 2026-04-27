"""
BrowserMCPClient
================
Thin async context manager that connects to any MCP server via stdio and
exposes its tools as native LangChain BaseTool objects.

The agent does not know or care which MCP server is connected. It receives
`browser.tools` and the LLM decides everything: which tools to call, with
what arguments, and when to stop.

Usage:
    async with BrowserMCPClient("npx", ["chrome-devtools-mcp@latest"]) as browser:
        agent = create_react_agent(llm, browser.tools)
        result = await agent.ainvoke(...)
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class BrowserMCPClient:
    """
    Connect to any MCP server and expose its tools as LangChain BaseTools.

    Uses session-based connection to ensure all tool calls go through
    the same persistent MCP server connection (same browser instance).
    """

    def __init__(
        self,
        command: str,
        args: List[str],
        env: Optional[Dict[str, str]] = None,
        server_name: str = "browser",
    ) -> None:
        """
        Args:
            command: The executable to run (e.g., "npx").
            args: Arguments to pass (e.g., ["chrome-devtools-mcp@latest"]).
            env: Optional extra environment variables for the subprocess.
            server_name: Logical name for the connection (for logging).
        """
        self.command = command
        self.args = args
        self.env = env
        self.server_name = server_name
        self._client: Any = None
        self._session: Any = None
        self._session_cm: Any = None
        self.tools: List[Any] = []  # list[BaseTool] — populated on __aenter__

    async def __aenter__(self) -> "BrowserMCPClient":
        from langchain_mcp_adapters.client import MultiServerMCPClient
        from langchain_mcp_adapters.tools import load_mcp_tools

        server_cfg: Dict[str, Any] = {
            "command": self.command,
            "args": self.args,
            "transport": "stdio",
        }
        if self.env:
            server_cfg["env"] = self.env

        logger.info(
            "Connecting to MCP server '%s': %s %s",
            self.server_name,
            self.command,
            " ".join(self.args),
        )

        self._client = MultiServerMCPClient({self.server_name: server_cfg})

        # Use session-based approach for persistent connection
        # This ensures all tool calls use the same browser instance
        self._session_cm = self._client.session(self.server_name)
        self._session = await self._session_cm.__aenter__()
        self.tools = await load_mcp_tools(self._session)

        logger.info(
            "MCP server '%s' ready — %d tools discovered: %s",
            self.server_name,
            len(self.tools),
            [t.name for t in self.tools],
        )
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        # Close the session first
        if self._session_cm is not None:
            try:
                await self._session_cm.__aexit__(exc_type, exc_val, exc_tb)
            except Exception as e:
                logger.warning("Error closing MCP session: %s", e)

        # Then close the client
        if self._client is not None:
            if hasattr(self._client, "close"):
                await self._client.close()
            elif hasattr(self._client, "aclose"):
                await self._client.aclose()

        logger.info("MCP server '%s' disconnected.", self.server_name)
