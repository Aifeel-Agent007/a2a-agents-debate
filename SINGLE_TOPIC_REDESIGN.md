# Moderator Redesign: Single-Topic Round-Based Debates

## Overview

사회자 시스템을 단순화하여 **부주제 생성 없이 단일 주제로만 토론**하도록 변경했습니다.

## What Changed

### 주요 변경사항

1. **Subtopic 생성 제거** - 더 이상 4-6개 부주제로 나누지 않음
2. **단순 라운드 기반** - 5라운드 고정 (설정 가능)
3. **Research 유지** - MCP search를 통한 주제 배경 조사는 유지
4. **시간 배분 제거** - 중요도 기반 시간 배분 로직 제거
5. **자동 전환 제거** - 라운드 완료 조건이 단순해짐 (4명 발언 = 1라운드 완료)

### System Flow

**Old Flow (Subtopic-based)**:
```
research_topic → generate_subtopics → initialize_subtopic →
decide_speaker → collect → check_round_complete →
check_subtopic_status → [continue or move] →
move_to_next_subtopic → [next subtopic or finalize]
```

**New Flow (Simple Round-based)**:
```
research_topic → decide_speaker → collect →
check_round_complete → [continue round or next round] →
check_debate_complete → [continue debate or finalize]
```

## Modified Files

### 1. [src/moderator/agent.py](src/moderator/agent.py)

**Backed up**: 기존 버전은 `agent_subtopic_backup.py`로 백업됨

**Removed Nodes**:
- `_generate_subtopics()` - 부주제 생성
- `_initialize_subtopic()` - 부주제 초기화
- `_check_subtopic_status()` - 부주제 상태 확인
- `_move_to_next_subtopic()` - 다음 부주제로 이동

**New/Modified Nodes**:
- `_research_topic()` - 기존과 동일하게 MCP search 사용
- `_check_debate_complete()` - 라운드 완료 후 다음 라운드 시작 여부 결정
- `_has_more_rounds()` - 더 이상 라운드가 남았는지 확인
- `_finalize_debate()` - 단순화된 최종 요약

**New State Fields**:
```python
{
    "round_number": 1,      # 현재 라운드 번호
    "max_rounds": 5,        # 최대 라운드 수 (기본 5)
}
```

**Removed State Fields**:
- `subtopics`
- `current_subtopic_index`
- `total_allocated_minutes`
- `should_move_subtopic`
- `has_more_subtopics`

### 2. [src/shared/models.py](src/shared/models.py)

**Changed**: `DebateState` TypedDict

**Before**:
```python
class DebateState(TypedDict):
    topic: str
    research_data: str
    subtopics: list[dict]
    current_subtopic_index: int
    total_allocated_minutes: int
    speakers_this_round: list[str]
    next_speaker: str | None
    panel_responses: list[dict]
    debate_history: list[dict]
    should_continue: bool
    final_summary: str | None
```

**After**:
```python
class DebateState(TypedDict):
    topic: str
    research_data: str
    round_number: int            # New
    max_rounds: int              # New
    speakers_this_round: list[str]
    next_speaker: str | None
    panel_responses: list[dict]
    debate_history: list[dict]
    final_summary: str | None
```

### 3. [src/moderator/agent_executor.py](src/moderator/agent_executor.py)

**Modified**: Artifact generation

**Removed Artifacts**:
- `subtopics_overview` - 부주제 개요 제거

**Modified Artifacts**:
- `debate_history` - 라운드별로 그룹화 (부주제 아님)
- `debate_data` - JSON 구조 단순화

**New Structure**:
```python
{
    "topic": "...",
    "total_rounds": 5,
    "total_responses": 20,
    "total_time_minutes": 42.5,
    "panel_responses": [...],
    "final_summary": "..."
}
```

## Round Management

### Round Structure

각 라운드:
- 4명의 패널리스트 발언 (right_politician, right_scholar, left_politician, left_scholar)
- 발언 순서는 LLM이 토론 맥락을 고려하여 결정
- 모든 패널이 발언하면 라운드 완료

### Debate Flow

1. **Research Phase**: MCP search로 주제 배경 조사
2. **Round 1-5**: 각 라운드마다 4명 발언
3. **Finalization**: 최종 요약 생성

### Time Tracking

- 2000자 = 1분 기준 유지
- 전체 토론 시간 = (모든 응답의 총 문자 수) / 2000
- 부주제별 시간 배분 제거됨

## Panelist Messages

Panelists now receive simpler context:

**Before** (Subtopic-based):
```
Main Topic: 인공지능과 일자리

All Subtopics for this debate:
1. 일자리 대체
2. 새로운 직업
...

Current Focus (Subtopic 1/6):
Title: 일자리 대체
Description: ...
Allocated Time: 19.6 minutes

Previous responses in this subtopic:
...
```

**After** (Single-topic):
```
토론 주제: 인공지능과 일자리
현재 라운드: 1

이전 발언 내용:
(최근 4개 응답)
```

## Test Results

Created [scripts/test_simple_debate.py](scripts/test_simple_debate.py) to verify:

**Test Results** ✅
```
Testing Simple Single-Topic Debate System
================================================================================

✓ Moderator created with 4 tools
✓ Graph nodes: 10 nodes (simplified from 13)
✓ Research completed: 12,471 characters
✓ Round management: Initialized (rounds 1-5)
✓ Graph structure: Simplified (no subtopics)

Summary:
   - Research phase: ✓ Working
   - Round management: ✓ Initialized
   - Graph structure: ✓ Simplified
```

## Configuration

### Max Rounds

기본값: 5 라운드

변경하려면 `_research_topic` 에서 수정:
```python
return {
    **state,
    "research_data": research_data,
    "round_number": 1,
    "max_rounds": 5,  # 여기서 변경
}
```

## Usage

변경 없음 - 기존과 동일하게 사용:

```bash
# Start panelists
./start_panelists.sh

# Start moderator
./start_moderator.sh

# Run debate
./run_debate.sh
```

사회자는 이제:
1. 주제 조사 (MCP 사용)
2. 5라운드 동안 토론 진행 (각 라운드 4명 발언)
3. 최종 요약 생성

## Benefits

1. **단순성** - 복잡한 부주제 관리 로직 제거
2. **예측 가능성** - 항상 5라운드 진행 (20개 발언)
3. **명확한 구조** - 라운드 기반으로 토론 진행 파악 용이
4. **빠른 실행** - 부주제 생성 및 전환 로직 제거로 속도 향상
5. **집중도** - 하나의 주제에 대해 깊이 있는 토론 가능

## Comparison

| Feature | Subtopic-based | Single-topic |
|---------|----------------|--------------|
| 주제 분할 | 4-6개 부주제 | 단일 주제 |
| 시간 배분 | 중요도 기반 자동 배분 | 없음 |
| 라운드 수 | 가변 (부주제당 여러 라운드) | 고정 (5라운드) |
| 전환 로직 | LLM 판단 + 시간 제한 | 라운드 완료 시 자동 |
| 발언 수 | 가변 (20-40개) | 고정 (20개) |
| 복잡도 | 높음 | 낮음 |
| 예측 가능성 | 낮음 | 높음 |
| MCP 사용 | Research + Subtopic 생성 | Research only |

## Backward Compatibility

**Breaking Changes**:
- State 구조 완전히 변경
- Subtopic 관련 필드 모두 제거
- Artifact 형식 변경

**Migration**:
- 기존 subtopic 기반 코드는 `agent_subtopic_backup.py` 참고
- 새로운 시스템으로 마이그레이션 필요
- 데이터 형식이 변경되어 기존 토론 데이터 호환 안 됨

## Rollback

기존 부주제 기반 시스템으로 되돌리려면:

```bash
# Restore subtopic-based version
cp src/moderator/agent_subtopic_backup.py src/moderator/agent.py

# Restore old DebateState in models.py
# (manually revert changes)
```

## Future Enhancements

가능한 개선 사항:
1. 라운드 수를 런타임에 설정 가능하도록
2. 라운드별 요약 생성 추가
3. 특정 라운드에서 조기 종료 옵션
4. 발언 순서 알고리즘 개선
5. 라운드별 통계 추가

## Documentation

- [Backup File](src/moderator/agent_subtopic_backup.py) - 기존 Subtopic 기반 버전
- [Test Script](scripts/test_simple_debate.py) - 단순 버전 검증 테스트
- This file - 구현 요약
