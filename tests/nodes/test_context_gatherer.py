"""Context Gatherer 노드 테스트."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from oncall_bot.state import OncallState, ParsedMessage


class TestContextGathererNode:
    async def test_skips_when_no_atlassian_config(self):
        """Atlassian 설정이 없으면 None을 반환한다."""
        from oncall_bot.config import Settings
        from oncall_bot.nodes.context_gatherer import create_context_gatherer_node

        settings = Settings(anthropic_api_key="", atlassian_base_url="")
        node = create_context_gatherer_node(settings)
        state: OncallState = {
            "parsed_message": ParsedMessage(raw_text="test", content="test"),
        }
        result = await node(state)
        assert result["context_result"] is None

    async def test_fetches_specific_tickets(self, settings):
        """특정 Jira 티켓을 조회한다."""
        from oncall_bot.nodes.context_gatherer import create_context_gatherer_node

        mock_jira = AsyncMock()
        mock_jira.get_issue = AsyncMock(return_value={
            "key": "PROJ-123",
            "title": "테스트 이슈",
            "description": "이슈 설명",
            "status": "Open",
            "comments": "",
        })
        mock_jira.close = AsyncMock()

        mock_conf = AsyncMock()
        mock_conf.close = AsyncMock()

        with (
            patch("oncall_bot.nodes.context_gatherer.JiraClient") as jira_cls,
            patch("oncall_bot.nodes.context_gatherer.ConfluenceClient") as conf_cls,
        ):
            jira_cls.from_settings.return_value = mock_jira
            conf_cls.from_settings.return_value = mock_conf

            node = create_context_gatherer_node(settings)
            state: OncallState = {
                "parsed_message": ParsedMessage(
                    raw_text="PROJ-123 에러",
                    jira_tickets=["PROJ-123"],
                    content="PROJ-123 에러",
                ),
            }
            result = await node(state)

            ctx = result["context_result"]
            assert ctx is not None
            assert len(ctx.jira_issues) == 1
            assert ctx.jira_issues[0].key == "PROJ-123"

    async def test_handles_api_failure(self, settings):
        """API 실패 시 None을 반환한다."""
        from oncall_bot.nodes.context_gatherer import create_context_gatherer_node

        with (
            patch("oncall_bot.nodes.context_gatherer.JiraClient") as jira_cls,
            patch("oncall_bot.nodes.context_gatherer.ConfluenceClient") as conf_cls,
        ):
            mock_jira = AsyncMock()
            mock_jira.get_issue = AsyncMock(side_effect=Exception("Network error"))
            mock_jira.search_issues = AsyncMock(side_effect=Exception("Network error"))
            mock_jira.close = AsyncMock()
            jira_cls.from_settings.return_value = mock_jira

            mock_conf = AsyncMock()
            mock_conf.search_pages = AsyncMock(side_effect=Exception("Network error"))
            mock_conf.close = AsyncMock()
            conf_cls.from_settings.return_value = mock_conf

            node = create_context_gatherer_node(settings)
            state: OncallState = {
                "parsed_message": ParsedMessage(raw_text="test", content="test"),
            }
            result = await node(state)
            ctx = result["context_result"]
            assert ctx is not None
            assert len(ctx.jira_issues) == 0
            assert len(ctx.confluence_pages) == 0
