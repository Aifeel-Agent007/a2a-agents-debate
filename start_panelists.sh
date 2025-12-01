#!/bin/bash

# Start all panelist servers in background with logging

# Change to script directory
cd "$(dirname "$0")"

echo "Starting panelist servers..."
echo "Note: Use 'kill \$(cat logs/*.pid)' to stop all servers"
echo ""

# Create logs directory if it doesn't exist
mkdir -p logs

# Start MCP Search Server
echo "Starting MCP Search Server..."
./mcp_servers/search/run.sh > logs/mcp_search.log 2>&1 &
echo $! > logs/mcp_search.pid
MCP_SEARCH_PID=$!
echo "  MCP Search Server: PID $MCP_SEARCH_PID"
echo ""

# Wait for MCP server to initialize
sleep 2

# Start right_politician
echo "Starting Right Politician on port 10001..."
uv run python -u -m src.panelist --persona right_politician --port 10001 > logs/right_politician.log 2>&1 &
echo $! > logs/right_politician.pid
RIGHT_POLITICIAN_PID=$!

# Start right_scholar
echo "Starting Right Scholar on port 10002..."
uv run python -u -m src.panelist --persona right_scholar --port 10002 > logs/right_scholar.log 2>&1 &
echo $! > logs/right_scholar.pid
RIGHT_SCHOLAR_PID=$!

# Start left_politician
echo "Starting Left Politician on port 10003..."
uv run python -u -m src.panelist --persona left_politician --port 10003 > logs/left_politician.log 2>&1 &
echo $! > logs/left_politician.pid
LEFT_POLITICIAN_PID=$!

# Start left_scholar
echo "Starting Left Scholar on port 10004..."
uv run python -u -m src.panelist --persona left_scholar --port 10004 > logs/left_scholar.log 2>&1 &
echo $! > logs/left_scholar.pid
LEFT_SCHOLAR_PID=$!

echo ""
echo "All servers started!"
echo "  MCP Search Server: PID $MCP_SEARCH_PID - log: logs/mcp_search.log"
echo "  Right Politician: PID $RIGHT_POLITICIAN_PID (port 10001) - log: logs/right_politician.log"
echo "  Right Scholar: PID $RIGHT_SCHOLAR_PID (port 10002) - log: logs/right_scholar.log"
echo "  Left Politician: PID $LEFT_POLITICIAN_PID (port 10003) - log: logs/left_politician.log"
echo "  Left Scholar: PID $LEFT_SCHOLAR_PID (port 10004) - log: logs/left_scholar.log"
echo ""
echo "To stop all servers, run:"
echo "  kill \$(cat logs/*.pid)"
echo ""
echo "To view logs:"
echo "  tail -f logs/right_politician.log"
echo ""
echo "Waiting for servers to initialize..."
sleep 5
echo "Panelists ready!"
