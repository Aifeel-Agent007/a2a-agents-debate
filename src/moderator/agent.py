"""Moderator LangGraph agent implementation."""

import os
import json
from typing import Any, Literal
import httpx
from langchain_anthropic import ChatAnthropic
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
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY environment variable not set")

        self.llm = ChatAnthropic(
            model="claude-sonnet-4-5-20250929",
            anthropic_api_key=api_key,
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

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph for moderator.

        Returns:
            Compiled StateGraph
        """
        workflow = StateGraph(dict)

        # Add nodes - use functools.partial for async functions with parameters
        from functools import partial

        workflow.add_node("initialize_debate", self._initialize_debate)
        workflow.add_node("decide_next_speaker", self._decide_next_speaker)
        workflow.add_node("collect_right_politician", partial(self._collect_panel_response, persona="right_politician"))
        workflow.add_node("collect_right_scholar", partial(self._collect_panel_response, persona="right_scholar"))
        workflow.add_node("collect_left_politician", partial(self._collect_panel_response, persona="left_politician"))
        workflow.add_node("collect_left_scholar", partial(self._collect_panel_response, persona="left_scholar"))
        workflow.add_node("check_round_complete", self._check_round_complete)
        workflow.add_node("analyze_responses", self._analyze_responses)
        workflow.add_node("decide_next", self._decide_next)
        workflow.add_node("finalize_debate", self._finalize_debate)

        # Set entry point
        workflow.set_entry_point("initialize_debate")

        # New flow: initialize → decide speaker → collect → check complete
        workflow.add_edge("initialize_debate", "decide_next_speaker")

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

        # From check_round_complete, either continue round or analyze
        workflow.add_conditional_edges(
            "check_round_complete",
            self._should_continue_round,
            {
                "continue_round": "decide_next_speaker",
                "analyze": "analyze_responses"
            }
        )

        workflow.add_edge("analyze_responses", "decide_next")

        # Conditional edge from decide_next
        workflow.add_conditional_edges(
            "decide_next",
            self._should_continue,
            {
                "continue": "decide_next_speaker",
                "end": "finalize_debate"
            }
        )

        workflow.add_edge("finalize_debate", END)

        return workflow.compile(checkpointer=self.memory)

    def _initialize_debate(self, state: dict[str, Any]) -> dict[str, Any]:
        """Initialize debate state.

        Args:
            state: Current state

        Returns:
            Updated state
        """
        logger.info(f"Initializing debate: {state.get('topic', '')}")

        return {
            **state,
            "round_number": 1,
            "max_rounds": 5,
            "panel_responses": [],
            "debate_history": [],
            "should_continue": True,
            "final_summary": None,
            "speakers_this_round": [],  # NEW: Track who spoke this round
            "next_speaker": None,  # NEW: Next speaker to be selected
        }

    def _decide_next_speaker(self, state: dict[str, Any]) -> dict[str, Any]:
        """Decide which panelist should speak next using LLM.

        Args:
            state: Current state

        Returns:
            Updated state with next_speaker selected
        """
        topic = state["topic"]
        round_number = state["round_number"]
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
        prompt = f"""당신은 토론 사회자입니다. 다음 발언자를 결정해야 합니다.

토론 주제: {topic}
현재 라운드: {round_number}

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
        round_number = state["round_number"]

        # Prepare previous context for rounds > 1
        previous_context = None
        if round_number > 1 and state.get("debate_history"):
            last_round = state["debate_history"][-1]
            prev_responses = last_round.get("panelist_responses", [])
            if prev_responses:
                context_parts = []
                for resp in prev_responses:
                    context_parts.append(
                        f"{resp.get('persona', 'Unknown')}: {resp.get('opinion', '')[:100]}..."
                    )
                previous_context = "\n".join(context_parts)

        # Build query message
        query = f"Topic: {topic}\nRound: {round_number}"
        if previous_context:
            query += f"\nContext: {previous_context}"

        try:
            # Send message to panelist
            client = self.panelist_clients[persona]
            request = SendMessageRequest(
                id=f"msg_{persona}_{round_number}",
                jsonrpc="2.0",
                method="message/send",
                params={
                    "message": {
                        "kind": "message",
                        "messageId": f"msg_{persona}_{round_number}",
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

                    # Add to panel responses
                    panel_responses = state.get("panel_responses", [])
                    panel_responses.append(response_data)

                    # Track that this speaker has spoken
                    speakers_this_round = state.get("speakers_this_round", [])
                    speakers_this_round.append(persona)

                    # Real-time output: emit artifact if updater is available
                    if self.task_updater:
                        await self._emit_panelist_response(self.task_updater, response_data, round_number)

                    return {
                        **state,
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
        round_number: int
    ) -> None:
        """Emit a panelist response as an artifact in real-time.

        Args:
            task_updater: TaskUpdater for emitting artifacts
            response_data: The panelist response data
            round_number: Current round number
        """
        try:
            persona = response_data.get("persona", "Unknown")
            stance = response_data.get("stance", "")
            opinion = response_data.get("opinion", "")

            # Format the response
            formatted_response = f"🔵 Round {round_number}\n\n{persona} ({stance}):\n{opinion}\n"

            # Log to console for real-time monitoring
            logger.info(f"\n{'─'*80}")
            logger.info(f"🔵 Round {round_number} - {persona} ({stance})")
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
                name=f"panelist_response_r{round_number}_{persona.replace(' ', '_')}"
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

    def _analyze_responses(self, state: dict[str, Any]) -> dict[str, Any]:
        """Analyze collected responses.

        Args:
            state: Current state

        Returns:
            Updated state
        """
        logger.info("Analyzing responses")

        topic = state["topic"]
        round_number = state["round_number"]
        panel_responses = state.get("panel_responses", [])

        # Create a round record
        round_data = {
            "round_number": round_number,
            "topic": topic,
            "panelist_responses": panel_responses,
            "summary": None
        }

        # Add to debate history
        debate_history = state.get("debate_history", [])
        debate_history.append(round_data)

        # Clear panel responses and speakers for next round
        return {
            **state,
            "debate_history": debate_history,
            "panel_responses": [],
            "speakers_this_round": []  # Reset for next round
        }

    def _decide_next(self, state: dict[str, Any]) -> dict[str, Any]:
        """Decide whether to continue or end the debate.

        Args:
            state: Current state

        Returns:
            Updated state
        """
        logger.info("Deciding whether to continue debate")

        round_number = state["round_number"]
        max_rounds = state["max_rounds"]
        debate_history = state.get("debate_history", [])

        # Check if we've reached max rounds
        if round_number >= max_rounds:
            logger.info(f"Reached max rounds ({max_rounds})")
            return {
                **state,
                "should_continue": False
            }

        # Use LLM to decide if we should continue
        if round_number >= 2:
            # Get last two rounds for comparison
            recent_rounds = debate_history[-2:]

            prompt = f"""당신은 토론 사회자입니다. 다음 토론 내용을 검토하고, 토론을 계속해야 하는지 판단하세요.

토론 주제: {state['topic']}
현재 라운드: {round_number}

최근 라운드 응답:
{json.dumps([r.get('panelist_responses', []) for r in recent_rounds], ensure_ascii=False, indent=2)}

다음 기준으로 판단하세요:
1. 새로운 관점이나 논점이 제기되고 있는가?
2. 패널들의 의견이 여전히 다양한가?
3. 논의가 심화되고 있는가?

"CONTINUE" 또는 "END" 중 하나만 답하세요."""

            response = self.llm.invoke(prompt)
            decision = response.content.strip().upper()

            should_continue = "CONTINUE" in decision

            logger.info(f"LLM decision: {decision} -> {'continue' if should_continue else 'end'}")

            return {
                **state,
                "should_continue": should_continue,
                "round_number": round_number + 1 if should_continue else round_number
            }

        # First round always continues
        return {
            **state,
            "should_continue": True,
            "round_number": round_number + 1
        }

    def _should_continue(self, state: dict[str, Any]) -> Literal["continue", "end"]:
        """Determine the next edge based on should_continue.

        Args:
            state: Current state

        Returns:
            "continue" or "end"
        """
        return "continue" if state.get("should_continue", False) else "end"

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

        # ===== 요약 생성 비활성화 =====
        # 요약 생성을 건너뛰고 기본 메시지만 반환합니다.
        # 요약을 다시 활성화하려면 아래 주석을 해제하고 이 섹션을 주석 처리하세요.

        summary = "토론이 완료되었습니다. (요약 생성 비활성화됨)"

        # ===== 원래 요약 생성 코드 (비활성화됨) =====
        # # Create comprehensive summary
        # prompt = f"""당신은 토론 사회자입니다. 다음 토론을 요약해주세요.

# 토론 주제: {topic}
# 총 라운드 수: {len(debate_history)}

# 토론 내용:
# {json.dumps(debate_history, ensure_ascii=False, indent=2)}

# 다음 형식으로 요약해주세요:
# 1. 주요 쟁점 요약
# 2. 각 패널의 핵심 입장
# 3. 토론에서 나온 주요 합의점과 차이점
# 4. 결론 및 시사점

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
        # Each round has 4 speakers + overhead, so 5 rounds needs ~30+ steps
        config = {
            "configurable": {"thread_id": context_id},
            "recursion_limit": 100  # Increased from default 25
        }
        result = await self.graph.ainvoke(inputs, config)

        logger.info("Debate completed")

        # Clear task updater
        self.task_updater = None

        return result
