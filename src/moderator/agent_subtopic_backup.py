"""Moderator LangGraph agent implementation."""

import os
import json
from typing import Any, Literal
import httpx
# from langchain_anthropic import ChatAnthropic  # Commented out - using OpenAI instead
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from a2a.client import A2AClient
from a2a.types import SendMessageRequest

from ..shared.models import DebateState, PanelistResponse, DebateRound
from ..shared.utils import setup_logging
from ..shared.mcp_tools import get_search_tools

logger = setup_logging(__name__)


class ModeratorAgent:
    """Moderator agent for orchestrating debates."""

    def __init__(self, panelist_urls: dict[str, str]):
        """Initialize moderator agent.

        Args:
            panelist_urls: Dictionary mapping persona types to their URLs
        """
        self.panelist_urls = panelist_urls

        # Initialize LLM
        # api_key = os.getenv("ANTHROPIC_API_KEY")  # Commented out - using OpenAI instead
        # if not api_key:
        #     raise ValueError("ANTHROPIC_API_KEY environment variable not set")

        # self.llm = ChatAnthropic(  # Commented out - using OpenAI instead
        #     model="claude-sonnet-4-5-20250929",
        #     anthropic_api_key=api_key,
        #     temperature=0.5,
        # )

        # Using OpenAI GPT-4 mini
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable not set")

        self.llm = ChatOpenAI(
            model="gpt-4o-mini",
            openai_api_key=api_key,
            temperature=0.5,
        )

        # Get MCP search tools
        self.tools = get_search_tools()

        # Create memory saver
        self.memory = MemorySaver()

        # Initialize A2A clients for panelists
        self.panelist_clients: dict[str, A2AClient] = {}
        for persona, url in panelist_urls.items():
            self.panelist_clients[persona] = A2AClient(
                httpx_client=httpx.AsyncClient(timeout=180.0),  # 180 second timeout for LLM + MCP tool processing
                url=url
            )

        # Task updater for real-time artifacts (not serialized in state)
        self.task_updater = None

        # Build graph
        self.graph = self._build_graph()

        logger.info(f"Initialized Moderator agent with {len(self.tools)} MCP tools")

    async def _research_topic(self, state: dict[str, Any]) -> dict[str, Any]:
        """Research the debate topic using MCP search tools.

        Args:
            state: Current state

        Returns:
            Updated state with research_data
        """
        topic = state["topic"]
        logger.info(f"Researching topic: {topic}")

        research_data = ""

        try:
            # Call search_web_tool
            search_tool = next((t for t in self.tools if t.name == "search_web_tool"), None)
            if search_tool:
                logger.info("Using search_web_tool...")
                search_results = await search_tool.ainvoke({
                    "query": topic,
                    "max_results": 5,
                    "search_depth": "advanced"
                })
                research_data += f"Search Results:\n{search_results}\n\n"

            # Call get_context_tool
            context_tool = next((t for t in self.tools if t.name == "get_context_tool"), None)
            if context_tool:
                logger.info("Using get_context_tool...")
                context_results = await context_tool.ainvoke({"query": topic})
                research_data += f"Context:\n{context_results}\n"

            logger.info(f"Research completed: {len(research_data)} characters")

        except Exception as e:
            logger.error(f"Error during research: {e}", exc_info=True)
            research_data = f"Research failed: {e}\nProceeding with generic subtopics."

        return {
            **state,
            "research_data": research_data
        }

    def _generate_subtopics(self, state: dict[str, Any]) -> dict[str, Any]:
        """Generate 4-6 subtopics with importance scores and time allocation.

        Args:
            state: Current state

        Returns:
            Updated state with subtopics
        """
        topic = state["topic"]
        research = state.get("research_data", "")
        logger.info("Generating subtopics...")

        prompt = f"""당신은 토론 사회자입니다. 다음 주제에 대한 토론을 4-6개의 부주제로 나누어주세요.

주제: {topic}

배경 지식:
{research[:2000] if research else '배경 지식 없음'}

각 부주제에 대해 다음을 제공하세요:
1. 제목 (간결하게, 10자 이내)
2. 설명 (2-3문장)
3. 중요도 점수 (1-10, 10이 가장 중요)

JSON 형식으로만 출력하세요 (다른 텍스트 없이):
{{
  "subtopics": [
    {{"title": "경제적 영향", "description": "AI가 경제와 고용에 미치는 영향을 다룹니다.", "importance_score": 8}},
    {{"title": "윤리적 문제", "description": "AI의 윤리적 딜레마와 책임 소재를 논의합니다.", "importance_score": 9}}
  ]
}}
"""

        try:
            response = self.llm.invoke(prompt)
            content = response.content.strip()

            # Extract JSON from response
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()

            data = json.loads(content)

            # Validate and calculate time allocations
            if "subtopics" not in data or not data["subtopics"]:
                raise ValueError("No subtopics generated")

            subtopics_data = data["subtopics"]
            if len(subtopics_data) < 4:
                raise ValueError(f"Only {len(subtopics_data)} subtopics generated, need at least 4")

            # Limit to 6 subtopics
            subtopics_data = subtopics_data[:6]

            total_score = sum(s.get("importance_score", 5) for s in subtopics_data)
            subtopics = []

            for i, st in enumerate(subtopics_data):
                score = st.get("importance_score", 5)
                allocated_min = (score / total_score) * 100
                subtopics.append({
                    "index": i,
                    "title": st.get("title", f"Subtopic {i+1}"),
                    "description": st.get("description", ""),
                    "importance_score": score,
                    "allocated_minutes": allocated_min,
                    "actual_minutes": 0.0,
                    "responses": []
                })

            logger.info(f"Generated {len(subtopics)} subtopics:")
            for st in subtopics:
                logger.info(f"  {st['index']+1}. {st['title']} ({st['allocated_minutes']:.1f} min)")

            return {
                **state,
                "subtopics": subtopics,
                "total_allocated_minutes": 100
            }

        except Exception as e:
            logger.error(f"Error generating subtopics: {e}", exc_info=True)

            # Fallback: Create generic subtopics with equal time
            fallback_subtopics = [
                {
                    "index": i,
                    "title": f"{topic} - 관점 {i+1}",
                    "description": f"{topic}에 대한 {i+1}번째 관점",
                    "importance_score": 5,
                    "allocated_minutes": 25.0,
                    "actual_minutes": 0.0,
                    "responses": []
                }
                for i in range(4)
            ]

            logger.info("Using fallback subtopics with equal time allocation")

            return {
                **state,
                "subtopics": fallback_subtopics,
                "total_allocated_minutes": 100
            }

    def _initialize_subtopic(self, state: dict[str, Any]) -> dict[str, Any]:
        """Initialize a subtopic for debate.

        Args:
            state: Current state

        Returns:
            Updated state
        """
        current_idx = state.get("current_subtopic_index", 0)
        subtopics = state["subtopics"]
        current_subtopic = subtopics[current_idx]

        logger.info(f"\n{'='*80}")
        logger.info(f"Starting Subtopic {current_idx + 1}/{len(subtopics)}")
        logger.info(f"Title: {current_subtopic['title']}")
        logger.info(f"Allocated Time: {current_subtopic['allocated_minutes']:.1f} minutes")
        logger.info(f"{'='*80}\n")

        return {
            **state,
            "current_subtopic_index": current_idx,
            "speakers_this_round": [],
            "panel_responses": []
        }

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph for moderator with subtopic-based flow.

        Returns:
            Compiled StateGraph
        """
        workflow = StateGraph(dict)

        # Add nodes - use functools.partial for async functions with parameters
        from functools import partial

        # New subtopic-based nodes
        workflow.add_node("research_topic", self._research_topic)
        workflow.add_node("generate_subtopics", self._generate_subtopics)
        workflow.add_node("initialize_subtopic", self._initialize_subtopic)

        # Speaker and collection nodes (same as before)
        workflow.add_node("decide_next_speaker", self._decide_next_speaker)
        workflow.add_node("collect_right_politician", partial(self._collect_panel_response, persona="right_politician"))
        workflow.add_node("collect_right_scholar", partial(self._collect_panel_response, persona="right_scholar"))
        workflow.add_node("collect_left_politician", partial(self._collect_panel_response, persona="left_politician"))
        workflow.add_node("collect_left_scholar", partial(self._collect_panel_response, persona="left_scholar"))

        # Round and subtopic management nodes
        workflow.add_node("check_round_complete", self._check_round_complete)
        workflow.add_node("check_subtopic_status", self._check_subtopic_status)
        workflow.add_node("move_to_next_subtopic", self._move_to_next_subtopic)

        # Finalization
        workflow.add_node("finalize_debate", self._finalize_debate)

        # Set entry point - start with research
        workflow.set_entry_point("research_topic")

        # New flow: research → generate → initialize first subtopic
        workflow.add_edge("research_topic", "generate_subtopics")
        workflow.add_edge("generate_subtopics", "initialize_subtopic")
        workflow.add_edge("initialize_subtopic", "decide_next_speaker")

        # Conditional routing to selected speaker
        workflow.add_conditional_edges(
            "decide_next_speaker",
            self._route_to_speaker,
            {
                "right_politician": "collect_right_politician",
                "right_scholar": "collect_right_scholar",
                "left_politician": "collect_left_politician",
                "left_scholar": "collect_left_scholar"
            }
        )

        # After collection, check if round is complete
        workflow.add_edge("collect_right_politician", "check_round_complete")
        workflow.add_edge("collect_right_scholar", "check_round_complete")
        workflow.add_edge("collect_left_politician", "check_round_complete")
        workflow.add_edge("collect_left_scholar", "check_round_complete")

        # From check_round_complete, either continue round or check subtopic status
        workflow.add_conditional_edges(
            "check_round_complete",
            self._should_continue_round,
            {
                "continue_round": "decide_next_speaker",
                "analyze": "check_subtopic_status"
            }
        )

        # From check_subtopic_status, either continue subtopic or move to next
        workflow.add_conditional_edges(
            "check_subtopic_status",
            self._should_move_subtopic,
            {
                "continue_subtopic": "decide_next_speaker",
                "move_subtopic": "move_to_next_subtopic"
            }
        )

        # From move_to_next_subtopic, either initialize next or finalize
        workflow.add_conditional_edges(
            "move_to_next_subtopic",
            self._has_more_subtopics,
            {
                "next_subtopic": "initialize_subtopic",
                "finalize": "finalize_debate"
            }
        )

        workflow.add_edge("finalize_debate", END)

        return workflow.compile(checkpointer=self.memory)


    def _check_subtopic_status(self, state: dict[str, Any]) -> dict[str, Any]:
        """Check if subtopic should continue or move to next.

        Args:
            state: Current state

        Returns:
            Updated state with should_move_subtopic flag
        """
        current_idx = state["current_subtopic_index"]
        subtopics = state["subtopics"]
        subtopic = subtopics[current_idx]

        # Calculate actual time used (characters / 2000)
        # 2000 chars = 1 minute of speaking time
        total_chars = sum(
            len(r.get("opinion", "")) + len(r.get("reasoning", ""))
            for r in subtopic["responses"]
        )
        actual_minutes = total_chars / 2000.0

        # Update subtopic
        subtopic["actual_minutes"] = actual_minutes

        # Check if over allocation
        allocated = subtopic["allocated_minutes"]
        over_limit = actual_minutes > allocated * 1.2  # 20% buffer

        logger.info(f"Subtopic time check: {actual_minutes:.1f}/{allocated:.1f} min")

        # Ask LLM if discussion is productive
        if not over_limit and len(subtopic["responses"]) >= 4:
            recent_responses = subtopic["responses"][-4:]  # Last round

            # Simplified responses for LLM
            simplified_responses = [
                {
                    "persona": r.get("persona", "Unknown"),
                    "opinion": r.get("opinion", "")[:200]  # First 200 chars
                }
                for r in recent_responses
            ]

            prompt = f"""다음 부주제에 대한 토론이 계속되어야 할까요?

부주제: {subtopic['title']}
현재 토론 시간: {actual_minutes:.1f}분 / 배정 시간: {allocated:.1f}분

최근 발언:
{json.dumps(simplified_responses, ensure_ascii=False, indent=2)}

판단 기준:
1. 새로운 관점이 제시되고 있는가?
2. 토론이 심화되고 있는가?
3. 패널들이 반복적인 주장만 하고 있지는 않은가?

"CONTINUE" 또는 "MOVE" 중 하나만 답하세요."""

            try:
                response = self.llm.invoke(prompt)
                decision = response.content.strip().upper()
                should_move = "MOVE" in decision
                logger.info(f"LLM decision: {decision} -> {'move' if should_move else 'continue'}")
            except Exception as e:
                logger.error(f"Error in LLM decision: {e}")
                should_move = False

        elif over_limit:
            should_move = True
            logger.info(f"Subtopic exceeded time limit (20% buffer), forcing move")
        else:
            # Not enough responses yet, continue
            should_move = False

        # If continuing, reset speakers_this_round and panel_responses for next round
        if not should_move:
            return {
                **state,
                "subtopics": subtopics,
                "should_move_subtopic": should_move,
                "speakers_this_round": [],  # Reset for next round
                "panel_responses": []  # Reset for next round
            }

        # Update state
        return {
            **state,
            "subtopics": subtopics,
            "should_move_subtopic": should_move
        }

    def _move_to_next_subtopic(self, state: dict[str, Any]) -> dict[str, Any]:
        """Move to next subtopic or prepare to end debate.

        Args:
            state: Current state

        Returns:
            Updated state
        """
        current_idx = state["current_subtopic_index"]
        subtopics = state["subtopics"]

        # Save current subtopic to history
        debate_history = state.get("debate_history", [])
        debate_history.append({
            "subtopic": subtopics[current_idx].copy(),
            "responses": subtopics[current_idx]["responses"].copy()
        })

        # Check if more subtopics
        if current_idx + 1 < len(subtopics):
            logger.info(f"Moving to next subtopic ({current_idx + 2}/{len(subtopics)})")
            return {
                **state,
                "current_subtopic_index": current_idx + 1,
                "debate_history": debate_history,
                "has_more_subtopics": True
            }
        else:
            logger.info("All subtopics completed")
            # Calculate total time used
            total_time = sum(st["actual_minutes"] for st in subtopics)
            logger.info(f"Total debate time: {total_time:.1f} minutes")

            return {
                **state,
                "debate_history": debate_history,
                "has_more_subtopics": False
            }

    def _decide_next_speaker(self, state: dict[str, Any]) -> dict[str, Any]:
        """Decide which panelist should speak next using LLM.

        Args:
            state: Current state

        Returns:
            Updated state with next_speaker selected
        """
        topic = state["topic"]
        subtopics = state.get("subtopics", [])
        current_idx = state.get("current_subtopic_index", 0)
        current_subtopic = subtopics[current_idx] if subtopics else {}
        speakers_this_round = state.get("speakers_this_round", [])

        # Available speakers who haven't spoken this round
        all_speakers = ["right_politician", "right_scholar", "left_politician", "left_scholar"]
        available_speakers = [s for s in all_speakers if s not in speakers_this_round]

        # Get recent statements for context
        panel_responses = state.get("panel_responses", [])
        recent_statements = ""
        if panel_responses:
            last_three = panel_responses[-3:]
            recent_statements = "\n".join([
                f"{r.get('persona', 'Unknown')}: {r.get('opinion', '')[:150]}..."
                for r in last_three
            ])

        # Build prompt for LLM to decide next speaker
        subtopic_info = f"Subtopic {current_idx + 1}/{len(subtopics)}: {current_subtopic.get('title', '')}" if current_subtopic else "No subtopic"

        prompt = f"""당신은 토론 사회자입니다. 다음 발언자를 결정해야 합니다.

토론 주제: {topic}
현재 부주제: {subtopic_info}

이번 라운드 발언 현황:
- 발언 완료: {', '.join(speakers_this_round) if speakers_this_round else '없음'}
- 발언 대기: {', '.join(available_speakers)}

최근 발언 내용:
{recent_statements if recent_statements else '아직 발언 없음'}

다음 발언자를 결정할 때 고려사항:
1. 토론의 흐름: 방금 나온 주장에 대해 누가 반박하거나 지지하면 토론이 활발해질까?
2. 공평성: 모든 패널이 고르게 발언 기회를 가져야 함
3. 진영 균형: 우파-좌파가 번갈아 발언하면 토론이 더 역동적
4. 역할 다양성: 정치인-학자가 번갈아 발언하면 실용성과 이론이 조화

다음 중 한 명만 선택하세요:
{chr(10).join(f'- {s}' for s in available_speakers)}

답변 형식: 선택한 패널리스트 ID만 출력 (예: right_politician)
"""

        response = self.llm.invoke(prompt)
        next_speaker = response.content.strip().lower()

        # Validate selection
        if next_speaker not in available_speakers:
            # Fallback to first available
            next_speaker = available_speakers[0]
            logger.warning(f"LLM selected invalid speaker, using fallback: {next_speaker}")

        logger.info(f"Next speaker selected: {next_speaker}")

        return {
            **state,
            "next_speaker": next_speaker
        }

    def _route_to_speaker(self, state: dict[str, Any]) -> str:
        """Route to the selected speaker node.

        Args:
            state: Current state

        Returns:
            Node name to route to
        """
        return state.get("next_speaker", "right_politician")

    async def _collect_panel_response(
        self,
        state: dict[str, Any],
        persona: str
    ) -> dict[str, Any]:
        """Collect response from a panelist.

        Args:
            state: Current state
            persona: Persona type

        Returns:
            Updated state
        """
        logger.info(f"Collecting response from {persona}")

        topic = state["topic"]
        subtopics = state["subtopics"]
        current_idx = state["current_subtopic_index"]
        current_subtopic = subtopics[current_idx]

        # Prepare previous context from this subtopic
        previous_context = ""
        if current_subtopic["responses"]:
            context_parts = []
            for resp in current_subtopic["responses"][-4:]:  # Last 4 responses
                context_parts.append(
                    f"{resp.get('persona', 'Unknown')}: {resp.get('opinion', '')[:150]}..."
                )
            previous_context = "\n".join(context_parts)

        # Build query message with full subtopic context
        query = f"""Main Topic: {topic}

All Subtopics for this debate:
{chr(10).join(f"{i+1}. {st['title']}" for i, st in enumerate(subtopics))}

Current Focus (Subtopic {current_idx + 1}/{len(subtopics)}):
Title: {current_subtopic['title']}
Description: {current_subtopic['description']}
Allocated Time: {current_subtopic['allocated_minutes']:.1f} minutes

Previous responses in this subtopic:
{previous_context if previous_context else '(첫 발언입니다)'}
"""

        try:
            # Send message to panelist
            client = self.panelist_clients[persona]
            request = SendMessageRequest(
                id=f"msg_{persona}_{current_idx}_{len(current_subtopic['responses'])}",
                jsonrpc="2.0",
                method="message/send",
                params={
                    "message": {
                        "kind": "message",
                        "messageId": f"msg_{persona}_{current_idx}_{len(current_subtopic['responses'])}",
                        "parts": [{"kind": "text", "text": query}],
                        "role": "user"
                    }
                }
            )

            response = await client.send_message(request)

            # Extract response from artifacts
            result = response.root.result
            artifacts = result.artifacts or []

            if artifacts:
                artifact = artifacts[0]
                text_parts = [p for p in artifact.parts if p.root.kind == "text"]
                if text_parts:
                    response_data = json.loads(text_parts[0].root.text)

                    # Add to current subtopic responses
                    current_subtopic["responses"].append(response_data)

                    # Add to panel responses (for current round)
                    panel_responses = state.get("panel_responses", [])
                    panel_responses.append(response_data)

                    # Track that this speaker has spoken
                    speakers_this_round = state.get("speakers_this_round", [])
                    speakers_this_round.append(persona)

                    # Real-time output: emit artifact if updater is available
                    if self.task_updater:
                        await self._emit_panelist_response(
                            self.task_updater,
                            response_data,
                            current_idx,
                            current_subtopic['title']
                        )

                    return {
                        **state,
                        "subtopics": subtopics,  # Updated with new response
                        "panel_responses": panel_responses,
                        "speakers_this_round": speakers_this_round
                    }

        except Exception as e:
            logger.error(f"Error collecting response from {persona}: {e}", exc_info=True)

        return state

    async def _emit_panelist_response(
        self,
        task_updater,
        response_data: dict[str, Any],
        subtopic_index: int,
        subtopic_title: str
    ) -> None:
        """Emit a panelist response as an artifact in real-time.

        Args:
            task_updater: TaskUpdater for emitting artifacts
            response_data: The panelist response data
            subtopic_index: Current subtopic index
            subtopic_title: Current subtopic title
        """
        try:
            persona = response_data.get("persona", "Unknown")
            stance = response_data.get("stance", "")
            opinion = response_data.get("opinion", "")

            # Format the response
            formatted_response = f"🔵 Subtopic {subtopic_index + 1}: {subtopic_title}\n\n{persona} ({stance}):\n{opinion}\n"

            # Log to console for real-time monitoring
            logger.info(f"\n{'─'*80}")
            logger.info(f"🔵 Subtopic {subtopic_index + 1}: {subtopic_title}")
            logger.info(f"{persona} ({stance})")
            logger.info(f"{'─'*80}")
            logger.info(f"{opinion}")
            logger.info(f"{'─'*80}\n")

            # Emit as artifact
            await task_updater.add_artifact(
                parts=[
                    {
                        "kind": "text",
                        "text": formatted_response,
                    }
                ],
                name=f"panelist_response_s{subtopic_index}_{persona.replace(' ', '_')}"
            )

            logger.info(f"Emitted real-time response for {persona}")

        except Exception as e:
            logger.error(f"Error emitting panelist response: {e}", exc_info=True)

    def _check_round_complete(self, state: dict[str, Any]) -> dict[str, Any]:
        """Check if all panelists have spoken this round.

        Args:
            state: Current state

        Returns:
            Updated state (unchanged)
        """
        speakers_this_round = state.get("speakers_this_round", [])
        logger.info(f"Round status: {len(speakers_this_round)}/4 speakers have spoken")

        return state

    def _should_continue_round(self, state: dict[str, Any]) -> Literal["continue_round", "analyze"]:
        """Determine if the round should continue or move to analysis.

        Args:
            state: Current state

        Returns:
            "continue_round" if more speakers needed, "analyze" if round complete
        """
        speakers_this_round = state.get("speakers_this_round", [])

        # Check if all 4 panelists have spoken
        if len(speakers_this_round) >= 4:
            logger.info("Round complete, moving to analysis")
            return "analyze"
        else:
            logger.info(f"Round continues ({len(speakers_this_round)}/4 speakers)")
            return "continue_round"


    def _should_move_subtopic(self, state: dict[str, Any]) -> Literal["continue_subtopic", "move_subtopic"]:
        """Determine if we should move to next subtopic.

        Args:
            state: Current state

        Returns:
            "continue_subtopic" or "move_subtopic"
        """
        return "move_subtopic" if state.get("should_move_subtopic", False) else "continue_subtopic"

    def _has_more_subtopics(self, state: dict[str, Any]) -> Literal["next_subtopic", "finalize"]:
        """Determine if there are more subtopics.

        Args:
            state: Current state

        Returns:
            "next_subtopic" or "finalize"
        """
        return "next_subtopic" if state.get("has_more_subtopics", False) else "finalize"

    def _finalize_debate(self, state: dict[str, Any]) -> dict[str, Any]:
        """Finalize the debate and create summary.

        Args:
            state: Current state

        Returns:
            Updated state with final summary
        """
        logger.info("Finalizing debate")

        topic = state["topic"]
        debate_history = state.get("debate_history", [])
        subtopics = state.get("subtopics", [])

        # Calculate total debate time
        total_time = sum(st["actual_minutes"] for st in subtopics)
        allocated_time = sum(st["allocated_minutes"] for st in subtopics)

        logger.info(f"Total debate time: {total_time:.1f} minutes (allocated: {allocated_time:.1f})")

        # ===== 요약 생성 비활성화 =====
        # 요약 생성을 건너뛰고 기본 메시지만 반환합니다.

        summary = f"""토론이 완료되었습니다. (요약 생성 비활성화됨)

총 {len(subtopics)}개의 부주제 토론 완료
- 총 토론 시간: {total_time:.1f}분 / 배정 시간: {allocated_time:.1f}분

부주제별 시간:
"""
        for st in subtopics:
            summary += f"- {st['title']}: {st['actual_minutes']:.1f}분 / {st['allocated_minutes']:.1f}분\n"

        # ===== 원래 요약 생성 코드 (비활성화됨) =====
        # # Create comprehensive summary by subtopic
        # prompt = f"""당신은 토론 사회자입니다. 다음 부주제별 토론을 요약해주세요.

# 토론 주제: {topic}
# 총 부주제 수: {len(debate_history)}

# 부주제별 토론 내용:
# {json.dumps([{
#     "subtopic": h["subtopic"]["title"],
#     "time": f"{h['subtopic']['actual_minutes']:.1f}/{h['subtopic']['allocated_minutes']:.1f} min",
#     "responses": h["responses"][:4]  # Limit to first 4 responses
# } for h in debate_history], ensure_ascii=False, indent=2)}

# 다음 형식으로 요약해주세요:
# 1. 각 부주제별 주요 쟁점
# 2. 패널들의 핵심 입장 차이
# 3. 주요 합의점과 차이점
# 4. 전체 토론 결론 및 시사점

# 명확하고 구조화된 한국어로 작성하세요."""

        # response = self.llm.invoke(prompt)
        # summary = response.content
        # ===== 원래 코드 끝 =====

        return {
            **state,
            "final_summary": summary
        }

    async def run_debate(self, topic: str, context_id: str, task_updater=None) -> dict[str, Any]:
        """Run a complete debate.

        Args:
            topic: Debate topic
            context_id: Context ID for memory
            task_updater: Optional TaskUpdater for real-time artifact emission

        Returns:
            Final debate state
        """
        logger.info(f"Starting debate on: {topic}")

        # Store task updater as instance variable (not in state to avoid serialization issues)
        self.task_updater = task_updater

        # Prepare input
        inputs = {
            "topic": topic
        }

        # Run graph with increased recursion limit
        # With subtopics: 6 subtopics × multiple rounds × 4 speakers + overhead
        # Need much higher limit for subtopic-based debates
        config = {
            "configurable": {"thread_id": context_id},
            "recursion_limit": 1000  # Increased for subtopic-based debates
        }
        result = await self.graph.ainvoke(inputs, config)

        logger.info("Debate completed")

        # Clear task updater
        self.task_updater = None

        return result
