# Moderator Decision Logic: Round Continuation Check

## Overview

사회자가 **매 라운드가 끝날 때마다** LLM을 사용하여 토론 계속 여부를 판단하도록 개선했습니다.

## What Changed

### Before

- 무조건 5라운드까지 진행
- 라운드 수만 체크하여 종료 여부 결정
- 토론 품질이나 반복성 고려 안 함

### After

- **Round 3부터** 매 라운드 종료 시 LLM이 판단
- 4가지 기준으로 토론 계속 여부 결정:
  1. 새로운 관점이나 논점이 제시되는가?
  2. 토론이 심화되고 발전하는가?
  3. 반복적인 주장만 하는가?
  4. 핵심 쟁점이 충분히 다루어졌는가?

## Decision Flow

```
Round 1: 4명 발언 → Continue (자동)
    ↓
Round 2: 4명 발언 → Continue (자동)
    ↓
Round 3: 4명 발언 → LLM 판단 → CONTINUE or STOP
    ↓
Round 4: 4명 발언 → LLM 판단 → CONTINUE or STOP
    ↓
Round 5: 4명 발언 → Stop (최대 라운드)
```

## Implementation Details

### 1. Decision Function: `_check_debate_complete()`

**Location**: [src/moderator/agent.py:436-528](src/moderator/agent.py#L436-L528)

**Logic**:
```python
def _check_debate_complete(state):
    round_number = state["round_number"]
    max_rounds = state["max_rounds"]

    # Case 1: Max rounds reached
    if round_number >= max_rounds:
        return {"should_continue_debate": False}

    # Case 2: Round 3+ - Ask LLM
    if round_number >= 3:
        # Get last round responses
        last_round = [r for r in responses if r["round_number"] == round_number]

        # Ask LLM for decision
        decision = llm.invoke(prompt_with_last_round)

        if "STOP" in decision:
            return {"should_continue_debate": False}

    # Case 3: Continue to next round
    return {
        "round_number": round_number + 1,
        "should_continue_debate": True
    }
```

**LLM Prompt**:
```
당신은 토론 사회자입니다. 현재 토론을 계속 진행해야 할지 판단해주세요.

토론 주제: {topic}
현재 라운드: {round_number}/{max_rounds}
총 발언 수: {total_responses}

최근 라운드 발언 내용:
{last_round_responses_summary}

판단 기준:
1. 새로운 관점이나 논점이 계속 제시되고 있는가?
2. 토론이 심화되고 발전하고 있는가?
3. 패널들이 반복적인 주장만 하고 있지는 않은가?
4. 주제에 대한 핵심 쟁점들이 충분히 다루어졌는가?

한 단어로만 답하세요: CONTINUE 또는 STOP
```

### 2. Validation Function: `_has_more_rounds()`

**Location**: [src/moderator/agent.py:530-554](src/moderator/agent.py#L530-L554)

**Logic**:
```python
def _has_more_rounds(state):
    should_continue = state.get("should_continue_debate", True)

    # Check moderator decision first
    if not should_continue:
        return "finalize"

    # Then check round limit
    if round_number <= max_rounds:
        return "continue_debate"
    else:
        return "finalize"
```

### 3. State Changes

**Added to DebateState**:
```python
class DebateState(TypedDict):
    # ... existing fields ...
    should_continue_debate: bool  # NEW: LLM decision flag
```

## Example Scenarios

### Scenario 1: High-Quality Debate

```
Round 1: 4 responses → Auto continue
Round 2: 4 responses → Auto continue
Round 3: 4 responses → LLM: "CONTINUE" (new perspectives)
Round 4: 4 responses → LLM: "CONTINUE" (discussion deepening)
Round 5: 4 responses → Stop (max rounds)

Total: 20 responses, 5 rounds
```

### Scenario 2: Repetitive Debate

```
Round 1: 4 responses → Auto continue
Round 2: 4 responses → Auto continue
Round 3: 4 responses → LLM: "STOP" (becoming repetitive)

Total: 12 responses, 3 rounds (early termination)
```

### Scenario 3: Productive but Brief

```
Round 1: 4 responses → Auto continue
Round 2: 4 responses → Auto continue
Round 3: 4 responses → LLM: "STOP" (all key points covered)

Total: 12 responses, 3 rounds
```

## Benefits

1. **Dynamic Duration**
   - 토론이 생산적이면 계속 진행 (최대 5라운드)
   - 반복적이면 조기 종료 (최소 3라운드)

2. **Quality Control**
   - LLM이 토론 품질 평가
   - 새로운 논점 제시 여부 확인
   - 반복성 탐지

3. **Efficiency**
   - 불필요한 라운드 방지
   - 토론 시간 절약
   - 참여자 피로도 감소

4. **Flexibility**
   - 주제에 따라 가변적 길이
   - 복잡한 주제는 더 길게
   - 단순한 주제는 짧게

## Configuration

### Minimum Rounds Before LLM Check

기본값: Round 3부터 체크

변경하려면 `_check_debate_complete`에서:
```python
# Current: Check from round 3
if round_number >= 3:

# Change to: Check from round 2
if round_number >= 2:

# Change to: Check from round 4
if round_number >= 4:
```

### Response Sample Size for LLM

기본값: 최근 라운드 응답의 첫 300자

변경하려면:
```python
# Current: 300 characters
"opinion": r.get("opinion", "")[:300]

# Change to: 500 characters
"opinion": r.get("opinion", "")[:500]

# Change to: Full opinion
"opinion": r.get("opinion", "")
```

## Logging

토론 진행 중 로그에서 확인 가능:

```
INFO - Completed round 3/5
INFO - LLM debate continuation decision: CONTINUE
INFO -    → Continue to next round
INFO - Continuing to round 4

# 또는

INFO - Completed round 3/5
INFO - LLM debate continuation decision: STOP
INFO -    → Stop and finalize
INFO - LLM decided to stop debate at round 3
INFO - Debate stopped by moderator decision after round 3
```

## Edge Cases

### Error Handling

LLM 호출 실패 시:
```python
try:
    decision = self.llm.invoke(prompt)
except Exception as e:
    logger.error(f"Error in LLM decision: {e}")
    # Default to continuing (safe fallback)
    should_continue = True
```

### Max Rounds Override

최대 라운드에 도달하면 LLM 판단 무시:
```python
if round_number >= max_rounds:
    return {"should_continue_debate": False}
```

### Early Rounds

Round 1-2는 무조건 진행:
```python
if round_number >= 3:
    # Only check from round 3
```

## Testing

테스트 스크립트에서 확인 가능:
```bash
# Run debate and watch logs
./run_debate.sh

# Look for decision logs
tail -f logs/moderator.log | grep "debate continuation decision"
```

## Future Enhancements

1. **가중치 기준**
   - 각 판단 기준에 가중치 부여
   - 예: 새로운 관점 40%, 심화도 30%, 반복성 20%, 쟁점 커버 10%

2. **Historical Analysis**
   - 모든 라운드 비교
   - 논점 진화 추적
   - 패널 간 상호작용 분석

3. **Configurable Thresholds**
   - 최소/최대 라운드 설정 가능
   - 주제별 맞춤 설정

4. **Confidence Score**
   - LLM 응답에 확신도 점수 추가
   - 낮은 확신도면 계속 진행

5. **Multi-criteria Decision**
   - 각 기준별로 점수 산출
   - 종합 점수로 판단

## Related Documentation

- [SINGLE_TOPIC_REDESIGN.md](SINGLE_TOPIC_REDESIGN.md) - 단일 주제 시스템 전환
- [src/moderator/agent.py](src/moderator/agent.py) - Moderator 구현
- [src/shared/models.py](src/shared/models.py) - State 모델

## Version History

- **v1.0** (2025-12-03): Initial implementation
  - Round 3부터 LLM 판단
  - 4가지 기준 적용
  - CONTINUE/STOP 이진 결정
