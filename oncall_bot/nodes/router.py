"""Router 노드: 질문을 code/document/hybrid로 분류한다."""

from __future__ import annotations

import logging
from pathlib import Path

from oncall_bot.config import Settings
from oncall_bot.llm import structured_output
from oncall_bot.state import OncallState, RouteDecision

logger = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "router.md"


def create_router_node(settings: Settings):
    system_prompt = _PROMPT_PATH.read_text(encoding="utf-8")

    async def router_node(state: OncallState) -> dict:
        msg = state["parsed_message"]
        user_input = msg.content or msg.raw_text

        # Jira 티켓이 있으면 hybrid로 빠르게 결정
        if msg.jira_tickets:
            logger.info(f"Jira tickets detected, routing as hybrid: {msg.jira_tickets}")
            return {"question_type": "hybrid"}

        result = await structured_output(
            settings,
            schema=RouteDecision,
            system=system_prompt,
            user_message=user_input,
        )

        logger.info(f"Router decision: {result.question_type} ({result.reasoning})")
        return {"question_type": result.question_type}

    return router_node
