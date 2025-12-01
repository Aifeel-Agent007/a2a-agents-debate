# ReAct Pattern MCP Implementation

## 완료된 작업

### 1. ✅ ReAct 패턴 구현 (Panelist Agent)

**파일:** `src/panelist/agent.py`

패널리스트 에이전트가 이제 **제대로 된 ReAct 루프**를 실행합니다:

```python
async def _generate_response(self, state):
    # ReAct loop: 최대 5번 반복
    for iteration in range(max_iterations):
        response = await llm_with_tools.ainvoke(messages)
        
        # 도구 호출 확인
        if response.tool_calls:
            # 1. 도구 실행
            for tool_call in response.tool_calls:
                result = await tool.ainvoke(args)
                messages.append(ToolMessage(result))
            
            # 2. 다시 LLM에게 전달 (continue)
            continue
        else:
            # 3. 최종 답변 생성
            return response.content
```

**동작 방식:**
1. LLM이 도구를 호출하면 → 실행
2. 도구 결과를 메시지에 추가
3. 다시 LLM 호출 (도구 결과 반영)
4. 도구가 더 필요하면 반복
5. 도구가 필요없으면 최종 답변 생성

### 2. ✅ 실시간 도구 사용 로깅

**3단계 로깅 시스템:**

#### Level 1: Agent 레벨
```
🔍 우파 학자 using tool: search_web_tool
   Arguments: {'query': 'renewable energy 2024', 'max_results': 3}
```

#### Level 2: Tool 래퍼 레벨
```
🔍 [TOOL] search_web_tool called with query: 'renewable energy 2024'
```

#### Level 3: MCP Server 레벨
```
🌐 MCP Server: Calling search_web
   📝 Arguments: {'query': 'renewable energy 2024', 'max_results': 3}
✅ MCP Server: search_web completed
   📄 Result preview: Renewable energy sources accounted for...
```

### 3. ✅ 도구별 시각적 아이콘

각 도구마다 구분되는 아이콘:
- 🔍 `search_web_tool` - 웹 검색
- ❓ `get_quick_answer_tool` - 빠른 답변
- 📚 `get_context_tool` - 컨텍스트
- ✓ `verify_fact_tool` - 팩트 체크

## 사용 예시

### 시나리오: 원자력 에너지 토론

```
Round 1:
  패널리스트: "우파 학자"
  주제: "원자력 에너지가 청정 에너지 전환의 일부가 되어야 하는가?"
  
  [로그 출력]
  🔍 우파 학자 using tool: get_context_tool
     Arguments: {'query': 'nuclear energy clean transition 2024'}
  
  📚 [TOOL] get_context_tool called for topic: 'nuclear energy clean transition 2024'
  
  🌐 MCP Server: Calling get_context
     📝 Arguments: {'query': 'nuclear energy clean transition 2024', 'max_tokens': 4000}
  ✅ MCP Server: get_context completed
     📄 Result preview: Nuclear energy has emerged as a critical...
  
  ✅ Tool result: Nuclear energy has emerged as a critical component...
  
  [최종 답변 생성]
  의견: 원자력 에너지는 청정 에너지 전환에서 중요한 역할을 해야 합니다...
  근거: 최근 연구에 따르면 SMR(소형 모듈 원자로)...
```

## 토론 중 실시간 출력

토론을 실행하면 다음과 같이 볼 수 있습니다:

```bash
./run_debate.sh "원자력 에너지 토론"

# 출력 예시:
─────────────────────────────────────────────
Round 1 - 우파 학자 (우파)
─────────────────────────────────────────────
🔍 우파 학자 using tool: search_web_tool
   Arguments: {'query': 'nuclear energy advantages'}
🔍 [TOOL] search_web_tool called with query: 'nuclear energy advantages'
🌐 MCP Server: Calling search_web
✅ MCP Server: search_web completed
✅ Tool result: Recent studies show...

의견: 원자력은 탄소 배출 없는 에너지원입니다...
근거: 최근 데이터에 따르면...
─────────────────────────────────────────────
```

## 로그 파일 위치

모든 로그는 다음 위치에 저장됩니다:
```
logs/moderator_*.log    - 모더레이터 로그
logs/panelist_*.log     - 패널리스트 로그 (각 패널별)
```

실시간으로 보려면:
```bash
tail -f logs/*.log
```

## 도구 사용 통계 확인

로그에서 도구 사용을 검색:
```bash
# 어떤 도구가 사용되었는지
grep "\[TOOL\]" logs/*.log

# 검색 쿼리들
grep "search_web_tool called" logs/*.log

# 팩트체크 횟수
grep "verify_fact_tool called" logs/*.log
```

## 주요 파일 변경사항

### 1. src/panelist/agent.py
- `_generate_response` 메서드를 async로 변경
- ReAct 루프 구현 (최대 5번 반복)
- 도구 호출 감지 및 실행
- 도구 결과를 메시지 히스토리에 추가
- 최종 답변 생성

### 2. src/shared/mcp_tools.py
- 모든 레벨에 로깅 추가:
  - MCPSearchClient.call_tool()
  - 각 도구 래퍼 (search_web_tool 등)
- 시각적 아이콘 추가
- 결과 미리보기 로깅

## 성능 고려사항

### 도구 호출 횟수 제한
- 최대 5번 반복으로 제한
- 무한 루프 방지
- 대부분의 경우 1-2번 호출로 충분

### 비동기 처리
- 모든 도구 호출은 async
- MCP 서버와의 통신도 async
- 성능 최적화

## 디버깅

### 도구가 호출되지 않는 경우
1. 프롬프트 확인: "도구 사용은 선택사항입니다"
2. Claude가 도구 없이도 답변 가능하다고 판단
3. 정상 동작

### 도구 호출은 되지만 결과가 없는 경우
1. TAVILY_API_KEY 확인
2. MCP 서버 로그 확인
3. 네트워크 연결 확인

### 최종 답변이 생성되지 않는 경우
1. max_iterations (5번) 체크
2. 로그에서 마지막 response 확인
3. 메시지 히스토리 검사

## 향후 개선사항

### 1. 도구 사용 최적화
- 캐싱: 동일한 쿼리 반복 방지
- 배치 처리: 여러 도구 한번에 호출
- 스마트 선택: 가장 적합한 도구 선택

### 2. 모더레이터 ReAct
- 모더레이터도 동일한 패턴 적용
- 팩트체크 자동화
- 토론 흐름 분석

### 3. 분석 및 통계
- 도구 사용 빈도 분석
- 어떤 주제에서 많이 사용되는지
- 효과 측정 (도구 사용 vs 미사용)

## 테스트

### 단위 테스트
```bash
python test_mcp_integration.py
```

### 통합 테스트
```bash
# 도구 사용이 필요한 주제
./run_debate.sh "2024년 재생에너지 비율"

# 도구 없이도 가능한 주제  
./run_debate.sh "민주주의의 가치"
```

## 성공 지표

✅ 에이전트가 도구를 호출하고 최종 답변도 생성
✅ 실시간 로깅으로 도구 사용 추적 가능
✅ 토론이 정상적으로 진행
✅ 도구 결과가 답변에 반영됨

## 문서

- 전체 통합 가이드: `docs/MCP_INTEGRATION.md`
- MCP 서버 사용법: `mcp_servers/search/README.md`
- 빠른 시작: `mcp_servers/search/QUICKSTART.md`
