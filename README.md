# A2A Agents Debate System

Multi-agent debate system using A2A Protocol and LangGraph.

## Overview

This project consists of 5 independent AI agents:

- **Moderator Agent** (Port 10000): Orchestrates the debate
- **Optimist Panel** (Port 10001): Positive perspective, pro stance
- **Pessimist Panel** (Port 10002): Risk-focused perspective, con stance
- **Pragmatist Panel** (Port 10003): Balanced perspective, neutral stance
- **Idealist Panel** (Port 10004): Principle-focused perspective, conditional stance

## Architecture

```
User/Client
     |
     v
Moderator (10000) <-- A2A Protocol --> Panelists
     |
     +--- Optimist (10001)
     +--- Pessimist (10002)
     +--- Pragmatist (10003)
     +--- Idealist (10004)
```

## Key Features

- Multi-round debates with dynamic continuation
- 4 different personas with distinct viewpoints
- Structured opinion collection
- A2A Protocol for agent communication
- LangGraph for state-based orchestration

## Requirements

- Python 3.13+
- Anthropic API Key (Claude Sonnet 4.5)

## Installation

1. Setup environment:
```bash
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY
```

2. Install dependencies:
```bash
uv sync
```

## Usage

**IMPORTANT:** You need to open 6 separate terminal windows/tabs.

### Method 1: Manual Start (Recommended for Development)

Open 6 terminals and run each command:

**Terminal 1 - Optimist:**
```bash
uv run python -m src.panelist --persona optimist --port 10001
```

**Terminal 2 - Pessimist:**
```bash
uv run python -m src.panelist --persona pessimist --port 10002
```

**Terminal 3 - Pragmatist:**
```bash
uv run python -m src.panelist --persona pragmatist --port 10003
```

**Terminal 4 - Idealist:**
```bash
uv run python -m src.panelist --persona idealist --port 10004
```

**Terminal 5 - Moderator:**
Wait until all 4 panelists show "ready" messages, then:
```bash
uv run python -m src.moderator
```

**Terminal 6 - Test Client:**
Wait until moderator shows "ready" message, then:
```bash
uv run python src/client/test_debate.py
```

### Method 2: Background Script

```bash
# Start all panelists in background (logs in logs/ directory)
./start_panelists.sh

# In a new terminal, start moderator
./start_moderator.sh

# In another terminal, run test
./run_debate.sh

# To stop panelists:
kill $(cat logs/*.pid)
```

## Project Structure

```
src/
├── shared/           # Common models and utilities
├── panelist/         # Panel agent implementation
├── moderator/        # Moderator agent implementation
└── client/           # Test client
```

## Technology Stack

- A2A SDK: Agent-to-Agent communication
- LangGraph: State-based orchestration
- LangChain Anthropic: Claude integration
- Starlette/Uvicorn: ASGI server

## License

Educational project.
