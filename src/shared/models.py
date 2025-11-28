"""Shared data models for the debate system."""

from typing import TypedDict, Literal
from pydantic import BaseModel


class PanelistResponse(BaseModel):
    """Structured response from a panelist agent."""

    persona: str
    stance: Literal["pro", "con", "neutral", "conditional"]
    opinion: str
    reasoning: str
    round_number: int


class DebateRound(BaseModel):
    """Information about a single debate round."""

    round_number: int
    topic: str
    panelist_responses: list[PanelistResponse]
    summary: str | None = None


class DebateState(TypedDict):
    """State for the moderator's LangGraph."""

    topic: str
    round_number: int
    max_rounds: int
    panel_responses: list[PanelistResponse]
    debate_history: list[DebateRound]
    should_continue: bool
    final_summary: str | None
    current_panelist: str | None
