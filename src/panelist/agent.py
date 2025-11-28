"""Panelist LangGraph agent implementation."""

import os
from typing import Any
from langchain_anthropic import ChatAnthropic
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel

from ..shared.models import PanelistResponse
from ..shared.utils import setup_logging
from .personas import get_persona, PersonaType

logger = setup_logging(__name__)


class PanelistState(BaseModel):
    """State for panelist agent."""

    topic: str
    round_number: int
    previous_context: str | None = None
    response: str | None = None
    reasoning: str | None = None


class PanelistAgent:
    """Panelist agent using LangGraph."""

    def __init__(self, persona_type: PersonaType):
        """Initialize panelist agent.

        Args:
            persona_type: Type of persona for this panelist
        """
        self.persona_type = persona_type
        self.persona_config = get_persona(persona_type)

        # Initialize LLM
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY environment variable not set")

        self.llm = ChatAnthropic(
            model="claude-sonnet-4-5-20250929",
            anthropic_api_key=api_key,
            temperature=0.7,
        )

        # Create memory saver
        self.memory = MemorySaver()

        # Build graph
        self.graph = self._build_graph()

        logger.info(f"Initialized {self.persona_config['name']} agent")

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph for panelist.

        Returns:
            Compiled StateGraph
        """
        workflow = StateGraph(dict)

        # Add nodes
        workflow.add_node("generate_response", self._generate_response)

        # Set entry point
        workflow.set_entry_point("generate_response")

        # Add edge to end
        workflow.add_edge("generate_response", END)

        return workflow.compile(checkpointer=self.memory)

    def _generate_response(self, state: dict[str, Any]) -> dict[str, Any]:
        """Generate response based on persona.

        Args:
            state: Current state

        Returns:
            Updated state with response
        """
        topic = state.get("topic", "")
        round_number = state.get("round_number", 1)
        previous_context = state.get("previous_context", "")

        # Build prompt
        context_info = ""
        if previous_context and round_number > 1:
            context_info = f"\n\n이전 라운드 정보:\n{previous_context}"

        prompt = f"""{self.persona_config['system_prompt']}

토론 주제: {topic}
현재 라운드: {round_number}{context_info}

위 토론 주제에 대해 당신의 관점에서 의견을 제시해주세요.

응답은 다음 형식으로 작성해주세요:
1. 의견 (Opinion): 당신의 주장을 명확하게 2-3문장으로 작성
2. 근거 (Reasoning): 당신의 의견을 뒷받침하는 논리적 근거를 3-5문장으로 작성"""

        # Generate response
        response = self.llm.invoke(prompt)
        response_text = response.content

        # Parse response (simple split for now)
        lines = response_text.split('\n')
        opinion_lines = []
        reasoning_lines = []
        current_section = None

        for line in lines:
            line = line.strip()
            if not line:
                continue

            if '의견' in line or 'Opinion' in line or line.startswith('1.'):
                current_section = 'opinion'
                # Extract text after the label
                if ':' in line:
                    opinion_lines.append(line.split(':', 1)[1].strip())
            elif '근거' in line or 'Reasoning' in line or line.startswith('2.'):
                current_section = 'reasoning'
                # Extract text after the label
                if ':' in line:
                    reasoning_lines.append(line.split(':', 1)[1].strip())
            elif current_section == 'opinion':
                opinion_lines.append(line)
            elif current_section == 'reasoning':
                reasoning_lines.append(line)

        opinion = ' '.join(opinion_lines) if opinion_lines else response_text[:200]
        reasoning = ' '.join(reasoning_lines) if reasoning_lines else response_text

        return {
            **state,
            "response": opinion,
            "reasoning": reasoning,
        }

    async def get_opinion(
        self,
        topic: str,
        round_number: int,
        context_id: str,
        previous_context: str | None = None,
    ) -> PanelistResponse:
        """Get opinion on a debate topic.

        Args:
            topic: Debate topic
            round_number: Current round number
            context_id: Context ID for memory
            previous_context: Previous round context

        Returns:
            Structured panelist response
        """
        # Prepare input
        inputs = {
            "topic": topic,
            "round_number": round_number,
            "previous_context": previous_context,
        }

        # Run graph
        config = {"configurable": {"thread_id": context_id}}
        result = await self.graph.ainvoke(inputs, config)

        # Create response
        return PanelistResponse(
            persona=self.persona_config["name"],
            stance=self.persona_config["stance"],  # type: ignore
            opinion=result.get("response", "No opinion generated"),
            reasoning=result.get("reasoning", "No reasoning provided"),
            round_number=round_number,
        )
