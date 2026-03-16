"""General Answerer 노드: RAG 컨텍스트 기반 문서 질문 답변."""

from __future__ import annotations

import logging
from pathlib import Path

from oncall_bot.config import Settings
from oncall_bot.llm import generate_text
from oncall_bot.state import OncallState

logger = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "general_answerer.md"


def create_general_answerer_node(settings: Settings):
    system_prompt = _PROMPT_PATH.read_text(encoding="utf-8")

    async def general_answerer_node(state: OncallState) -> dict:
        msg = state["parsed_message"]
        rag = state.get("rag_result")

        # RAG 컨텍스트 구성
        if rag and rag.retrieved_chunks:
            context_text = "\n\n---\n\n".join(
                f"[{c.page_title}]\n{c.content}"
                for c in rag.retrieved_chunks
            )
            sources_text = "\n".join(
                f"- <{url}|{url}>" for url in rag.source_pages
            ) if rag.source_pages else "출처 URL 없음"
        else:
            context_text = "관련 문서를 찾지 못했습니다."
            sources_text = ""

        user_prompt = f"""다음 질문에 제공된 문서를 기반으로 답변해줘.

## 질문
{msg.content or msg.raw_text}

## 검색된 문서
{context_text}

## 출처
{sources_text}

## 지시사항
- 제공된 문서 내용만 기반으로 답변하라.
- 답변에 출처를 포함하라.
- Slack mrkdwn 형식으로 작성하라.
- 2000자 이내로 작성하라."""

        try:
            text = await generate_text(
                settings,
                system=system_prompt,
                user_message=user_prompt,
            )
            return {"slack_message": text[:2000]}
        except Exception as e:
            logger.error(f"General answering failed: {e}")
            return {"slack_message": f"답변 생성 중 오류가 발생했습니다: {e}"}

    return general_answerer_node
