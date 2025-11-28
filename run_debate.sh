#!/bin/bash

# Run test debate client

echo "Running test debate..."
echo "Make sure all servers (panelists and moderator) are running!"
echo ""

# Use uv run to ensure proper environment
cd "$(dirname "$0")"
uv run python src/client/test_debate.py
