"""MCP tools integration for debate agents.

This module provides LangChain tool wrappers that call Tavily API directly,
bypassing the FastMCP layer due to async resource management issues.
"""

import os
import json
from typing import Any
from dotenv import load_dotenv
from tavily import AsyncTavilyClient
from langchain_core.tools import tool

from .utils import setup_logging

logger = setup_logging(__name__)

# Load environment variables
load_dotenv()


def get_tavily_client() -> AsyncTavilyClient:
    """Get a Tavily client instance.

    Returns:
        AsyncTavilyClient instance
    """
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise ValueError("TAVILY_API_KEY environment variable not set")
    return AsyncTavilyClient(api_key=api_key)


# LangChain tool wrappers calling Tavily directly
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
    print(f"\n🔍 [SEARCH TOOL] search_web_tool", flush=True)
    print(f"   Query: '{query}'", flush=True)
    print(f"   Max results: {max_results}, Depth: {search_depth}", flush=True)
    logger.info(f"🔍 [TOOL] search_web_tool called with query: '{query}'")

    try:
        client = get_tavily_client()

        print(f"🌐 [TAVILY API] Performing search...", flush=True)
        result = await client.search(
            query=query,
            max_results=max_results,
            search_depth=search_depth,
            include_answer=include_answer
        )

        # Format results
        formatted = f"Search results for: {query}\n\n"

        if include_answer and result.get('answer'):
            formatted += f"Answer: {result['answer']}\n\n"

        for i, item in enumerate(result.get('results', []), 1):
            formatted += f"{i}. {item.get('title', 'No title')}\n"
            formatted += f"   URL: {item.get('url', 'No URL')}\n"
            formatted += f"   {item.get('content', 'No content')}\n\n"

        print(f"✅ [TAVILY API] Search completed - {len(result.get('results', []))} results", flush=True)
        logger.info(f"✅ Search completed: {len(result.get('results', []))} results")

        return formatted

    except Exception as e:
        error_msg = f"Error searching web: {str(e)}"
        print(f"❌ [TAVILY API] {error_msg}", flush=True)
        logger.error(f"❌ {error_msg}", exc_info=True)
        return error_msg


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
    print(f"\n❓ [ANSWER TOOL] get_quick_answer_tool", flush=True)
    print(f"   Question: '{question}'", flush=True)
    print(f"   Search depth: {search_depth}", flush=True)
    logger.info(f"❓ [TOOL] get_quick_answer_tool called with question: '{question}'")

    try:
        client = get_tavily_client()

        print(f"🌐 [TAVILY API] Getting quick answer...", flush=True)
        answer = await client.qna_search(
            query=question,
            search_depth=search_depth
        )

        print(f"✅ [TAVILY API] Answer received", flush=True)
        logger.info(f"✅ Answer received: {answer[:100]}...")

        return answer

    except Exception as e:
        error_msg = f"Error getting answer: {str(e)}"
        print(f"❌ [TAVILY API] {error_msg}", flush=True)
        logger.error(f"❌ {error_msg}", exc_info=True)
        return error_msg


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
    print(f"\n📚 [CONTEXT TOOL] get_context_tool", flush=True)
    print(f"   Topic: '{query}'", flush=True)
    print(f"   Max tokens: {max_tokens}, Depth: {search_depth}", flush=True)
    logger.info(f"📚 [TOOL] get_context_tool called for topic: '{query}'")

    try:
        client = get_tavily_client()

        print(f"🌐 [TAVILY API] Getting context...", flush=True)
        context = await client.get_search_context(
            query=query,
            max_tokens=max_tokens,
            search_depth=search_depth
        )

        print(f"✅ [TAVILY API] Context received - {len(context)} characters", flush=True)
        logger.info(f"✅ Context received: {len(context)} characters")

        return context

    except Exception as e:
        error_msg = f"Error getting context: {str(e)}"
        print(f"❌ [TAVILY API] {error_msg}", flush=True)
        logger.error(f"❌ {error_msg}", exc_info=True)
        return error_msg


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
    print(f"\n✓ [VERIFY TOOL] verify_fact_tool", flush=True)
    print(f"   Claim: '{claim}'", flush=True)
    if context:
        print(f"   Context: '{context[:100]}...'", flush=True)
    logger.info(f"✓ [TOOL] verify_fact_tool called for claim: '{claim}'")

    try:
        client = get_tavily_client()

        # Build search query
        search_query = claim
        if context:
            search_query += f" {context}"

        print(f"🌐 [TAVILY API] Verifying fact...", flush=True)

        # Get both answer and search results
        answer = await client.qna_search(
            query=f"Is this claim true: {claim}",
            search_depth="advanced"
        )

        search_response = await client.search(
            query=search_query,
            max_results=3,
            search_depth="advanced",
            include_answer=False
        )

        # Format response
        formatted = f"Fact check for: {claim}\n\n"
        formatted += f"Answer: {answer}\n\n"
        formatted += "Supporting evidence:\n"

        for i, item in enumerate(search_response.get('results', []), 1):
            formatted += f"{i}. {item.get('title', 'No title')}\n"
            formatted += f"   {item.get('content', 'No content')[:200]}...\n"
            formatted += f"   Source: {item.get('url', 'No URL')}\n\n"

        print(f"✅ [TAVILY API] Fact verification completed", flush=True)
        logger.info(f"✅ Fact verification completed")

        return formatted

    except Exception as e:
        error_msg = f"Error verifying fact: {str(e)}"
        print(f"❌ [TAVILY API] {error_msg}", flush=True)
        logger.error(f"❌ {error_msg}", exc_info=True)
        return error_msg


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
