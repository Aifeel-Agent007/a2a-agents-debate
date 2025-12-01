# Moderator Redesign: Subtopic-Based Time-Managed Debates

## Overview

The moderator has been completely redesigned to manage debates using a subtopic-based approach with intelligent time allocation, replacing the previous simple round-based system.

## What Changed

### Key Features

1. **Background Research** - Moderator uses MCP search tools to gather topic knowledge before generating subtopics
2. **Intelligent Subtopic Generation** - Creates 4-6 subtopics with importance scores
3. **Smart Time Allocation** - Distributes 100 minutes across subtopics based on importance
4. **Time Tracking** - Monitors speaking time (chars ÷ 2000 = minutes)
5. **Automatic Transitions** - Moves to next subtopic if time limit exceeded or discussion exhausted
6. **Panelist Context** - Panelists receive all subtopics and current focus in each message

### System Flow

**Old Flow (Round-based)**:
```
initialize → decide_speaker → collect → check_complete →
analyze → decide_next → [repeat or end]
```

**New Flow (Subtopic-based)**:
```
research_topic → generate_subtopics → initialize_subtopic →
decide_speaker → collect → check_round_complete →
check_subtopic_status → [continue or move] →
move_to_next_subtopic → [next subtopic or finalize]
```

## Modified Files

### 1. [src/shared/models.py](src/shared/models.py)

**Changed**: `DebateState` TypedDict

**Removed**:
- `round_number`, `max_rounds`, `current_panelist`

**Added**:
- `research_data`: Background research from MCP
- `subtopics`: List of subtopic objects
- `current_subtopic_index`: Current subtopic (0-based)
- `total_allocated_minutes`: Total time (~100 min)

### 2. [src/moderator/agent.py](src/moderator/agent.py)

**New Nodes**:
- `_research_topic()` - Use MCP search tools to gather background
- `_generate_subtopics()` - Create 4-6 subtopics with time allocation
- `_initialize_subtopic()` - Start a new subtopic
- `_check_subtopic_status()` - Check if should continue or move on
- `_move_to_next_subtopic()` - Transition to next subtopic

**Modified Nodes**:
- `_collect_panel_response()` - Now includes subtopic context in messages
- `_emit_panelist_response()` - Updated to show subtopic info
- `_finalize_debate()` - Groups summary by subtopics

**Removed Nodes**:
- `_initialize_debate()` - Replaced by research/generate flow
- `_analyze_responses()` - No longer needed
- `_decide_next()` - Replaced by subtopic status checking

**New Conditional Functions**:
- `_should_move_subtopic()` - Decide to continue or move
- `_has_more_subtopics()` - Check if more subtopics remain

**Rebuilt**:
- `_build_graph()` - Completely new graph structure

### 3. [src/moderator/agent_executor.py](src/moderator/agent_executor.py)

**Modified**: Artifact generation

**New Artifacts**:
- `background_research` - Research data from MCP
- `subtopics_overview` - All subtopics with time allocations
- `debate_history` - Grouped by subtopics (not rounds)
- `debate_data` - JSON with subtopic information

## Subtopic Structure

Each subtopic has:
```python
{
    "index": 0,
    "title": "일자리 대체",
    "description": "AI와 자동화로 인해 사라질 직업군...",
    "importance_score": 10,  # 1-10 from LLM
    "allocated_minutes": 19.6,  # Based on importance
    "actual_minutes": 0.0,  # Tracked during debate
    "responses": []  # All responses for this subtopic
}
```

## Time Management

**Time Calculation**:
- Speaking time (not wall-clock time)
- Formula: `chars / 2000 = minutes`
- Example: 4000 char response = 2 minutes

**Allocation**:
- Total: 100 minutes (flexible 95-105)
- Based on importance scores from LLM
- Example: 10/10 importance → 19.6 min, 7/10 → 13.7 min

**Transition Logic**:
1. Check if 4 speakers have spoken (1 round)
2. If yes, calculate actual time used
3. If time > allocation × 1.2 (20% buffer), force move
4. Otherwise, ask LLM if discussion is productive
5. Move to next subtopic or continue based on decision

## Panelist Messages

Panelists now receive:
```
Main Topic: 인공지능과 일자리

All Subtopics for this debate:
1. 일자리 대체
2. 새로운 직업
3. 교육과 재교육
4. 노동시장 양극화
5. 정책적 대응
6. 인간-AI 협업

Current Focus (Subtopic 1/6):
Title: 일자리 대체
Description: AI와 자동화로 인해 사라질 직업군...
Allocated Time: 19.6 minutes

Previous responses in this subtopic:
(context from this subtopic)
```

## Test Results

Created [test_subtopic_debate.py](test_subtopic_debate.py) to verify:

**Test 1: Subtopic Generation** ✅
- Generated 6 subtopics
- Time allocation: 100.0 minutes exactly
- Importance-based distribution working

**Test 2: Time Tracking** ✅
- 16000 chars = 8.0 minutes
- Calculation correct

## Example Output

For topic "인공지능과 일자리":

```
Generated 6 subtopics:
  1. 일자리 대체 (19.6 min) - Importance: 10/10
  2. 새로운 직업 (17.6 min) - Importance: 9/10
  3. 교육과 재교육 (17.6 min) - Importance: 9/10
  4. 노동시장 양극화 (15.7 min) - Importance: 8/10
  5. 정책적 대응 (15.7 min) - Importance: 8/10
  6. 인간-AI 협업 (13.7 min) - Importance: 7/10
```

## Usage

No changes needed to existing scripts:

```bash
# Start panelists
./start_panelists.sh

# Start moderator
./start_moderator.sh

# Run debate (same as before)
./run_debate.sh
```

The moderator will now:
1. Research the topic using MCP
2. Generate 4-6 subtopics
3. Allocate 100 minutes across them
4. Progress through each subtopic
5. Track time and move on when needed

## Benefits

1. **Structured Debates** - Clear progression through subtopics
2. **Time Balanced** - Important topics get more time automatically
3. **Research-Informed** - Subtopics based on actual topic knowledge
4. **Flexible** - Can adapt to discussion quality
5. **Transparent** - Panelists know the full debate structure upfront

## Edge Cases Handled

1. **MCP Search Failure** - Falls back to generic subtopics
2. **LLM Invalid JSON** - Fallback to 4 equal-time subtopics
3. **Time Overflow** - 20% buffer allows flexibility
4. **Exhausted Discussion** - LLM checks if continuing is productive
5. **Empty Responses** - Gracefully handles missing data

## Backward Compatibility

**Breaking Changes**:
- State structure completely different
- Round-based logic replaced
- Artifacts formatted differently

**Migration Notes**:
- Old debate data won't work with new system
- Start fresh after this update
- No changes needed to panelist agents

## Future Improvements

Possible enhancements:
1. Enable summary generation (currently disabled)
2. Adjust time allocation algorithm
3. Add user-configurable total debate time
4. Allow manual subtopic override
5. Add subtopic priority/ordering options

## Documentation

- [Plan File](/.claude/plans/refactored-nibbling-glacier.md) - Detailed design doc
- [Test Script](test_subtopic_debate.py) - Verification tests
- This file - Implementation summary
