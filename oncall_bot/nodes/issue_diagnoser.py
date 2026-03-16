"""Issue Diagnoser 노드: 코드 분석 결과를 바탕으로 근본 원인 진단."""

from __future__ import annotations

import logging
from pathlib import Path

from oncall_bot.config import Settings
from oncall_bot.llm import structured_output
from oncall_bot.state import DiagnosisResult, OncallState

logger = logging.getLogger(__name__)

_COMMON_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "common.md"
_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "issue_diagnoser.md"


def create_issue_diagnoser_node(settings: Settings):
    common_prompt = _COMMON_PROMPT_PATH.read_text(encoding="utf-8")
    diagnoser_prompt = _PROMPT_PATH.read_text(encoding="utf-8")
    system_prompt = f"{common_prompt}\n\n{diagnoser_prompt}"

    async def issue_diagnoser_node(state: OncallState) -> dict:
        msg = state["parsed_message"]
        code_analysis = state.get("code_analysis")

        # 컨텍스트 섹션
        context_section = ""
        ctx = state.get("context_result")
        if ctx:
            jira_text = "\n".join(
                f"- [{i.key}] {i.title}: {i.description[:300]}"
                for i in ctx.jira_issues
            )
            conf_text = "\n".join(
                f"- {p.title}: {p.content[:300]}"
                for p in ctx.confluence_pages
            )
            context_section = f"\n## Jira/Confluence 맥락\n{jira_text}\n{conf_text}\n"

        # RAG 결과 섹션
        rag_section = ""
        rag = state.get("rag_result")
        if rag and rag.retrieved_chunks:
            rag_text = "\n".join(
                f"- [{c.page_title}] {c.content[:300]}"
                for c in rag.retrieved_chunks
            )
            rag_section = f"\n## 관련 문서 (RAG)\n{rag_text}\n"

        # 코드 분석 결과 섹션
        code_section = ""
        if code_analysis:
            analysis_text = code_analysis.details or code_analysis.summary
            code_section = f"\n## 코드 분석 결과\n{analysis_text}\n"

        user_prompt = f"""다음 티켓의 문제를 진단해줘.

## 원본 티켓
{msg.content or msg.raw_text}
{context_section}{rag_section}{code_section}
## 지시사항
- 코드 분석 결과를 기반으로 문제의 근본 원인을 파악하라.
- 영향 범위와 해결 방안을 구체적으로 제시하라."""

        try:
            result = await structured_output(
                settings,
                schema=DiagnosisResult,
                system=system_prompt,
                user_message=user_prompt,
            )
            logger.info(f"Diagnosis: category={result.category}, confidence={result.confidence}")
            return {"diagnosis": result}
        except Exception as e:
            logger.error(f"Diagnosis failed: {e}")
            return {
                "diagnosis": DiagnosisResult(
                    summary=f"진단 실패: {e}",
                    category="unknown",
                    confidence="low",
                )
            }

    return issue_diagnoser_node
