#!/bin/bash

# Quick start script for the Internet Search MCP Server

set -e

# Check if TAVILY_API_KEY is set
if [ -z "$TAVILY_API_KEY" ]; then
    echo "Error: TAVILY_API_KEY environment variable is not set"
    echo "Please add your Tavily API key to .env file"
    echo "Get your key from https://tavily.com"
    exit 1
fi

# Load environment variables
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
fi

# Run the MCP server
echo "Starting Internet Search MCP Server..."
echo "Using Python: $(which python)"
echo ""

python mcp/search/server.py
