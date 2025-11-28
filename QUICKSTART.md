# Quick Start Guide

## Step-by-Step Setup and Execution

### 1. Setup Environment (One-time)

```bash
# 1. Set your API key
echo "ANTHROPIC_API_KEY=your_actual_api_key" > .env

# 2. Install dependencies (already done if you ran uv sync)
uv sync
```

### 2. Start the System

**You need 6 terminal windows. Follow these steps in order:**

#### Terminal 1: Start Optimist Panelist
```bash
cd /Users/luisjang/Documents/Development/Study/ai/AIFFEL/AIFFELthon/project/a2a-agents-debate
uv run python -m src.panelist --persona optimist --port 10001
```
✅ Wait for: "Initialized 낙관주의자 agent"

#### Terminal 2: Start Pessimist Panelist
```bash
cd /Users/luisjang/Documents/Development/Study/ai/AIFFEL/AIFFELthon/project/a2a-agents-debate
uv run python -m src.panelist --persona pessimist --port 10002
```
✅ Wait for: "Initialized 비관주의자 agent"

#### Terminal 3: Start Pragmatist Panelist
```bash
cd /Users/luisjang/Documents/Development/Study/ai/AIFFEL/AIFFELthon/project/a2a-agents-debate
uv run python -m src.panelist --persona pragmatist --port 10003
```
✅ Wait for: "Initialized 실용주의자 agent"

#### Terminal 4: Start Idealist Panelist
```bash
cd /Users/luisjang/Documents/Development/Study/ai/AIFFEL/AIFFELthon/project/a2a-agents-debate
uv run python -m src.panelist --persona idealist --port 10004
```
✅ Wait for: "Initialized 이상주의자 agent"

#### Terminal 5: Start Moderator (AFTER all 4 panelists are ready)
```bash
cd /Users/luisjang/Documents/Development/Study/ai/AIFFEL/AIFFELthon/project/a2a-agents-debate
uv run python -m src.moderator
```
✅ Wait for: "Moderator server ready at http://localhost:10000"

#### Terminal 6: Run Test Debate (AFTER moderator is ready)
```bash
cd /Users/luisjang/Documents/Development/Study/ai/AIFFEL/AIFFELthon/project/a2a-agents-debate
uv run python src/client/test_debate.py
```

### 3. What to Expect

The test client will start a debate on the topic:
> "인공지능이 인간의 일자리를 대체하는 것에 대해 어떻게 생각하는가?"

You'll see:
1. Each panelist giving their opinion (round 1)
2. Moderator analyzing responses
3. Decision to continue or end debate
4. If continued, another round with updated context
5. Final summary of the entire debate

### 4. Stopping the System

In each terminal, press `Ctrl+C` to stop the server.

Or kill all processes:
```bash
pkill -f "src.panelist"
pkill -f "src.moderator"
```

## Troubleshooting

### Error: "ModuleNotFoundError: No module named 'a2a_sdk'"
- Make sure you're using `uv run` before the command
- Make sure you're in the correct directory
- Run `uv sync` to ensure dependencies are installed

### Error: "ANTHROPIC_API_KEY not set"
- Check that `.env` file exists in the project root
- Check that `ANTHROPIC_API_KEY=your_key` is set in `.env`
- No quotes needed around the key value

### Error: "Connection refused"
- Make sure all panelist servers are running BEFORE starting moderator
- Check that ports 10001-10004 are not already in use
- Wait a few seconds after starting each server

### Servers start but test hangs
- Check logs in each terminal for errors
- Verify all 5 servers show "ready" messages
- Make sure your API key is valid and has credits

## Custom Debate Topic

Edit `src/client/test_debate.py` and change the `topic` variable:

```python
# Line ~45
topic = "Your custom debate topic here"
```

Then run the test client again.
