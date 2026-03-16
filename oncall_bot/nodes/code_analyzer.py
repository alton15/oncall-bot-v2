"""Code Analyzer 노드: Claude Agent SDK + MCP 서버로 코드 분석."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, ResultMessage

from oncall_bot.config import Settings
from oncall_bot.state import CodeAnalysisResult, CodeReference, OncallState
from oncall_bot.tools.code_search import create_code_search_server

logger = logging.getLogger(__name__)

_COMMON_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "common.md"
_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "code_analyzer.md"

MAX_TOOL_ITERATIONS = 15


def create_code_analyzer_node(settings: Settings):
    common_prompt = _COMMON_PROMPT_PATH.read_text(encoding="utf-8")
    analyzer_prompt = _PROMPT_PATH.read_text(encoding="utf-8")
    system_prompt = f"{common_prompt}\n\n{analyzer_prompt}"

    async def code_analyzer_node(state: OncallState) -> dict:
        msg = state["parsed_message"]
        service_path = state.get("service_project_path") or state.get("worktree_path")

        if not service_path:
            logger.error("No service project path available for code analysis")
            return {
                "code_analysis": CodeAnalysisResult(
                    summary="코드 분석 불가: 서비스 프로젝트 경로가 설정되지 않음",
                    confidence="low",
                )
            }

        # 컨텍스트 섹션
        context_section = ""
        ctx = state.get("context_result")
        if ctx:
            jira_text = "\n".join(
                f"- [{i.key}] {i.title}: {i.description[:200]}"
                for i in ctx.jira_issues
            )
            conf_text = "\n".join(
                f"- {p.title}: {p.content[:200]}"
                for p in ctx.confluence_pages
            )
            context_section = f"\n## Jira/Confluence 맥락\n{jira_text}\n{conf_text}\n"

        user_prompt = f"""다음 티켓/질문과 관련된 코드를 찾아 분석해줘.

## 티켓 내용
{msg.content or msg.raw_text}
{context_section}
## 지시사항
- 분석 대상 프로젝트 경로: {service_path}
- 반드시 위 경로에서 코드를 탐색하라.
- 프로젝트의 코드를 탐색하여 티켓 내용과 관련된 모든 코드를 찾아라.
- 에러 메시지, API 엔드포인트, 함수명, 모듈명 등 키워드를 기반으로 검색하라.
- 분석 결과를 요약과 함께 반환하라."""

        try:
            options = ClaudeAgentOptions(
                system_prompt=system_prompt,
                model=settings.llm_model,
                permission_mode="bypassPermissions",
                max_turns=MAX_TOOL_ITERATIONS,
                mcp_servers={"code_search": create_code_search_server()},
            )

            final_text = ""
            async with ClaudeSDKClient(options=options) as client:
                await client.query(user_prompt)
                async for message in client.receive_response():
                    if isinstance(message, ResultMessage):
                        final_text = message.result or ""

            return {
                "code_analysis": CodeAnalysisResult(
                    summary=_extract_summary(final_text),
                    details=final_text,
                    references=_extract_references(final_text),
                    confidence="medium",
                )
            }
        except Exception as e:
            logger.error(f"Code analysis failed: {e}")
            return {
                "code_analysis": CodeAnalysisResult(
                    summary=f"코드 분석 실패: {e}",
                    confidence="low",
                )
            }

    return code_analyzer_node


def _extract_summary(text: str) -> str:
    """응답 텍스트에서 요약을 추출한다."""
    lines = text.strip().split("\n")
    for line in lines:
        stripped = line.strip().lstrip("#").strip()
        if stripped:
            return stripped[:200]
    return "코드 분석 완료"


def _extract_references(text: str) -> list[CodeReference]:
    """응답 텍스트에서 파일 참조를 추출한다."""
    refs = []
    pattern = r"[`]?([a-zA-Z0-9_/\-\.]+\.\w+)[`]?(?::(\d+))"
    for match in re.finditer(pattern, text):
        file_path = match.group(1)
        line = int(match.group(2))
        refs.append(CodeReference(file=file_path, line=line))
    return refs[:10]
