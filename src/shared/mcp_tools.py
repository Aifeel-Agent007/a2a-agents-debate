"""MCP tools integration for debate agents."""

import os
import json
from typing import Any
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from langchain_core.tools import tool

from .utils import setup_logging

logger = setup_logging(__name__)


class MCPSearchClient:
    """Client for MCP search server."""

    def __init__(self):
        """Initialize MCP search client."""
        self.server_params = StdioServerParameters(
            command="python",
            args=["mcp_servers/search/server.py"],
            env={
                **os.environ,
                "TAVILY_API_KEY": os.getenv("TAVILY_API_KEY", ""),
            },
        )
        self._session = None
        self._read = None
        self._write = None

    async def __aenter__(self):
        """Async context manager entry."""
        self._read, self._write = await stdio_client(self.server_params).__aenter__()
        self._session = await ClientSession(self._read, self._write).__aenter__()
        await self._session.initialize()
        logger.info("MCP Search client initialized")
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self._session:
            await self._session.__aexit__(exc_type, exc_val, exc_tb)
        logger.info("MCP Search client closed")

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> str:
        """Call an MCP tool.

        Args:
            tool_name: Name of the tool to call
            arguments: Tool arguments

        Returns:
            Tool result as string
        """
        if not self._session:
            raise RuntimeError("MCP client not initialized. Use async with.")

        try:
            # Log tool call
            logger.info(f"🌐 MCP Server: Calling {tool_name}")
            logger.info(f"   📝 Arguments: {arguments}")

            result = await self._session.call_tool(tool_name, arguments=arguments)

            # Extract text from result
            if hasattr(result, 'content') and result.content:
                text_parts = []
                for item in result.content:
                    if hasattr(item, 'text'):
                        text_parts.append(item.text)
                result_text = "\n".join(text_parts)
            else:
                result_text = str(result)

            logger.info(f"✅ MCP Server: {tool_name} completed")
            logger.info(f"   📄 Result preview: {result_text[:150]}...")

            return result_text

        except Exception as e:
            logger.error(f"❌ MCP Server: Error calling {tool_name}: {e}", exc_info=True)
            return f"Error: {str(e)}"


# Global MCP client instance (will be initialized when needed)
_mcp_client: MCPSearchClient | None = None


async def get_mcp_client() -> MCPSearchClient:
    """Get or create MCP client instance.

    Returns:
        MCP client instance
    """
    global _mcp_client
    if _mcp_client is None:
        _mcp_client = MCPSearchClient()
        await _mcp_client.__aenter__()
    return _mcp_client


# LangChain tool wrappers for MCP functions
@tool
async def search_web_tool(
    query: str,
    max_results: int = 5,
    search_depth: str = "basic",
    include_answer: bool = False,
) -> str:
    """Search the web for information about a topic.

    Use this tool to gather general information about debate topics,
    find supporting evidence for arguments, or explore different perspectives.

    Args:
        query: The search query or topic to search for
        max_results: Maximum number of search results to return (default: 5)
        search_depth: Search depth - "basic" for quick results, "advanced" for comprehensive (default: "basic")
        include_answer: Whether to include an AI-generated answer summarizing the results (default: False)

    Returns:
        Search results as formatted text
    """
    logger.info(f"🔍 [TOOL] search_web_tool called with query: '{query}'")
    client = await get_mcp_client()
    result = await client.call_tool(
        "search_web",
        arguments={
            "query": query,
            "max_results": max_results,
            "search_depth": search_depth,
            "include_answer": include_answer,
        },
    )
    return result


@tool
async def get_quick_answer_tool(
    question: str,
    search_depth: str = "advanced",
) -> str:
    """Get a quick, concise answer to a specific question.

    Use this tool for fact-checking claims made during debates,
    verifying specific details, or getting direct answers to questions.

    Args:
        question: The question to answer
        search_depth: Search depth - "advanced" recommended for accuracy (default: "advanced")

    Returns:
        A concise answer to the question
    """
    logger.info(f"❓ [TOOL] get_quick_answer_tool called with question: '{question}'")
    client = await get_mcp_client()
    result = await client.call_tool(
        "get_quick_answer",
        arguments={
            "question": question,
            "search_depth": search_depth,
        },
    )
    return result


@tool
async def get_context_tool(
    query: str,
    max_tokens: int = 4000,
    search_depth: str = "advanced",
) -> str:
    """Get comprehensive context about a topic for RAG applications.

    Use this tool to gather detailed background information about debate topics,
    get well-rounded context including multiple perspectives, or prepare
    for in-depth discussion.

    Args:
        query: The topic to get context about
        max_tokens: Maximum number of tokens in the returned context (default: 4000)
        search_depth: Search depth - "advanced" recommended for comprehensive context (default: "advanced")

    Returns:
        A formatted context string
    """
    logger.info(f"📚 [TOOL] get_context_tool called for topic: '{query}'")
    client = await get_mcp_client()
    result = await client.call_tool(
        "get_context",
        arguments={
            "query": query,
            "max_tokens": max_tokens,
            "search_depth": search_depth,
        },
    )
    return result


@tool
async def verify_fact_tool(
    claim: str,
    context: str = "",
) -> str:
    """Verify a factual claim by searching for supporting or contradicting evidence.

    Use this tool to fact-check statements made by other debate participants,
    validate claims with evidence, or check the accuracy of arguments.

    Args:
        claim: The factual claim to verify
        context: Optional context about the debate topic for more relevant results

    Returns:
        Verification result with evidence
    """
    logger.info(f"✓ [TOOL] verify_fact_tool called for claim: '{claim}'")
    client = await get_mcp_client()
    result = await client.call_tool(
        "verify_fact",
        arguments={
            "claim": claim,
            "context": context,
        },
    )
    return result


def get_search_tools() -> list:
    """Get all MCP search tools for LangGraph agents.

    Returns:
        List of LangChain tools
    """
    return [
        search_web_tool,
        get_quick_answer_tool,
        get_context_tool,
        verify_fact_tool,
    ]
