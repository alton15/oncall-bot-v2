"""E2E 그래프 테스트 (LLM 호출 mock)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from claude_agent_sdk import ResultMessage

from oncall_bot.state import (
    DiagnosisResult,
    OncallState,
    ParsedMessage,
    RouteDecision,
    Suggestion,
)


def _mock_claude_sdk_client(result_text: str):
    """ClaudeSDKClient async context manager mock을 생성한다."""
    result_message = MagicMock(spec=ResultMessage)
    result_message.result = result_text
    result_message.structured_output = None

    client = AsyncMock()
    client.query = AsyncMock()

    async def fake_receive():
        yield result_message

    client.receive_response = fake_receive

    ctx = AsyncMock()
    ctx.__aenter__ = AsyncMock(return_value=client)
    ctx.__aexit__ = AsyncMock(return_value=False)
    return ctx


class TestGraphRouting:
    """그래프 라우팅 로직 테스트."""

    async def test_code_path_executes_all_nodes(self, settings):
        """code 경로: router → prepare → context → code_analyzer → diagnoser → writer → cleanup."""
        from oncall_bot.graph import _build_graph_v2

        with (
            patch("oncall_bot.nodes.router.structured_output") as mock_router_so,
            patch(
                "oncall_bot.nodes.code_analyzer.ClaudeSDKClient",
                return_value=_mock_claude_sdk_client("auth.ts:42에서 토큰 검증 로직 발견"),
            ),
            patch("oncall_bot.nodes.code_analyzer.create_code_search_server"),
            patch("oncall_bot.nodes.issue_diagnoser.structured_output") as mock_diag_so,
            patch("oncall_bot.nodes.response_writer.generate_text") as mock_rw_gen,
            patch("oncall_bot.nodes.context_gatherer.JiraClient") as mock_jira,
            patch("oncall_bot.nodes.context_gatherer.ConfluenceClient") as mock_conf,
        ):
            # Router: code로 분류
            mock_router_so.return_value = RouteDecision(
                question_type="code", reasoning="에러 질문"
            )

            # Context gatherer: 빈 결과
            mock_jira_instance = AsyncMock()
            mock_jira_instance.search_issues = AsyncMock(return_value=[])
            mock_jira_instance.close = AsyncMock()
            mock_jira.from_settings.return_value = mock_jira_instance
            mock_conf_instance = AsyncMock()
            mock_conf_instance.search_pages = AsyncMock(return_value=[])
            mock_conf_instance.close = AsyncMock()
            mock_conf.from_settings.return_value = mock_conf_instance

            # Issue diagnoser: structured output
            mock_diag_so.return_value = DiagnosisResult(
                summary="토큰 만료 미처리",
                category="bug",
                root_cause="토큰 갱신 로직 누락",
                confidence="high",
                suggestions=[
                    Suggestion(action="토큰 갱신 로직 추가", file="auth.ts", priority="high")
                ],
            )

            # Response writer: generate_text
            mock_rw_gen.return_value = "*분석 결과*\n\n토큰 만료 미처리 버그"

            graph = _build_graph_v2(settings, retriever=None)
            state: OncallState = {
                "parsed_message": ParsedMessage(
                    raw_text="API 인증 에러",
                    content="API 인증 에러",
                ),
            }

            result = await graph.ainvoke(state)

            assert "slack_message" in result
            assert "분석 결과" in result["slack_message"]
            assert result["question_type"] == "code"


class TestMessageParsing:
    """API 요청 메시지 파싱 테스트."""

    def test_parse_with_version(self):
        from oncall_bot.api import AnalyzeRequest, _parse_message

        req = AnalyzeRequest(text="v1.2.3 API 에러 발생")
        parsed = _parse_message(req)

        assert parsed.version == "v1.2.3"
        assert "API 에러 발생" in parsed.content

    def test_parse_with_jira_tickets(self):
        from oncall_bot.api import AnalyzeRequest, _parse_message

        req = AnalyzeRequest(text="PROJ-123 TEAM-456 에러 원인 분석")
        parsed = _parse_message(req)

        assert "PROJ-123" in parsed.jira_tickets
        assert "TEAM-456" in parsed.jira_tickets

    def test_parse_with_explicit_jira(self):
        from oncall_bot.api import AnalyzeRequest, _parse_message

        req = AnalyzeRequest(text="에러 원인", jira_tickets=["PROJ-789"])
        parsed = _parse_message(req)

        assert parsed.jira_tickets == ["PROJ-789"]

    def test_parse_plain_text(self):
        from oncall_bot.api import AnalyzeRequest, _parse_message

        req = AnalyzeRequest(text="배포 프로세스가 어떻게 되나요?")
        parsed = _parse_message(req)

        assert parsed.version is None
        assert parsed.jira_tickets == []
        assert parsed.content == "배포 프로세스가 어떻게 되나요?"
