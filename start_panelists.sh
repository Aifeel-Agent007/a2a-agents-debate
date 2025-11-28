#!/bin/bash

# Start all panelist servers in background with logging

# Change to script directory
cd "$(dirname "$0")"

echo "Starting panelist servers..."
echo "Note: Use 'kill \$(cat logs/*.pid)' to stop all servers"
echo ""

# Create logs directory if it doesn't exist
mkdir -p logs

# Start optimist
echo "Starting Optimist on port 10001..."
uv run python -m src.panelist --persona optimist --port 10001 > logs/optimist.log 2>&1 &
echo $! > logs/optimist.pid
OPTIMIST_PID=$!

# Start pessimist
echo "Starting Pessimist on port 10002..."
uv run python -m src.panelist --persona pessimist --port 10002 > logs/pessimist.log 2>&1 &
echo $! > logs/pessimist.pid
PESSIMIST_PID=$!

# Start pragmatist
echo "Starting Pragmatist on port 10003..."
uv run python -m src.panelist --persona pragmatist --port 10003 > logs/pragmatist.log 2>&1 &
echo $! > logs/pragmatist.pid
PRAGMATIST_PID=$!

# Start idealist
echo "Starting Idealist on port 10004..."
uv run python -m src.panelist --persona idealist --port 10004 > logs/idealist.log 2>&1 &
echo $! > logs/idealist.pid
IDEALIST_PID=$!

echo ""
echo "All panelists started!"
echo "  Optimist: PID $OPTIMIST_PID (port 10001) - log: logs/optimist.log"
echo "  Pessimist: PID $PESSIMIST_PID (port 10002) - log: logs/pessimist.log"
echo "  Pragmatist: PID $PRAGMATIST_PID (port 10003) - log: logs/pragmatist.log"
echo "  Idealist: PID $IDEALIST_PID (port 10004) - log: logs/idealist.log"
echo ""
echo "To stop all panelists, run:"
echo "  kill \$(cat logs/*.pid)"
echo ""
echo "To view logs:"
echo "  tail -f logs/optimist.log"
echo ""
echo "Waiting for servers to initialize..."
sleep 5
echo "Panelists ready!"
