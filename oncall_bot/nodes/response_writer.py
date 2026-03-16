"""Response Writer 노드: 진단 결과를 Slack mrkdwn 형식으로 변환."""

from __future__ import annotations

import logging
from pathlib import Path

from oncall_bot.config import Settings
from oncall_bot.llm import generate_text
from oncall_bot.state import OncallState

logger = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "response_writer.md"


def create_response_writer_node(settings: Settings):
    system_prompt = _PROMPT_PATH.read_text(encoding="utf-8")

    async def response_writer_node(state: OncallState) -> dict:
        msg = state["parsed_message"]
        diagnosis = state.get("diagnosis")

        if not diagnosis:
            return {"slack_message": "진단 결과가 없습니다. 다시 시도해주세요."}

        user_prompt = f"""다음 진단 결과를 Slack 메시지로 작성해줘.

## 원본 티켓
{msg.content or msg.raw_text}

## 진단 결과
- 요약: {diagnosis.summary}
- 카테고리: {diagnosis.category}
- 근본 원인: {diagnosis.root_cause}
- 영향 범위: {diagnosis.impact}
- 확신도: {diagnosis.confidence}
- 제안사항: {', '.join(s.action for s in diagnosis.suggestions)}
- 상세: {diagnosis.details}

## 지시사항
- Slack mrkdwn 형식으로 작성하라.
- 2000자 이내로 작성하라.
- 진단 결과의 모든 핵심 정보를 포함하라."""

        try:
            text = await generate_text(
                settings,
                system=system_prompt,
                user_message=user_prompt,
            )
            return {"slack_message": text[:2000]}
        except Exception as e:
            logger.error(f"Response writing failed: {e}")
            return {"slack_message": f"응답 생성 중 오류가 발생했습니다: {e}"}

    return response_writer_node
