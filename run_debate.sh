#!/bin/bash

# Run test debate client

echo "Running test debate..."
echo "Make sure all servers (panelists and moderator) are running!"
echo ""

# Use uv run to ensure proper environment (with unbuffered output)
cd "$(dirname "$0")"
uv run python -u src/client/test_debate.py
