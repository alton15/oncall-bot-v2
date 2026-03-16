"""Router 노드 테스트."""

from __future__ import annotations

from unittest.mock import patch

from oncall_bot.state import OncallState, RouteDecision


class TestRouterNode:
    """Router 노드 테스트."""

    async def test_jira_tickets_route_to_hybrid(self, settings, parsed_message_hybrid):
        """Jira 티켓이 있으면 LLM 호출 없이 hybrid로 라우팅한다."""
        from oncall_bot.nodes.router import create_router_node

        with patch("oncall_bot.nodes.router.structured_output") as mock_so:
            node = create_router_node(settings)
            state: OncallState = {"parsed_message": parsed_message_hybrid}
            result = await node(state)

            assert result["question_type"] == "hybrid"
            # LLM이 호출되지 않아야 함
            mock_so.assert_not_called()

    async def test_code_question_routing(self, settings, parsed_message_code):
        """코드 질문은 LLM이 'code'로 분류한다."""
        from oncall_bot.nodes.router import create_router_node

        with patch("oncall_bot.nodes.router.structured_output") as mock_so:
            mock_so.return_value = RouteDecision(
                question_type="code", reasoning="에러 관련 질문"
            )
            node = create_router_node(settings)
            state: OncallState = {"parsed_message": parsed_message_code}
            result = await node(state)

            assert result["question_type"] == "code"

    async def test_document_question_routing(self, settings, parsed_message_document):
        """문서 질문은 LLM이 'document'로 분류한다."""
        from oncall_bot.nodes.router import create_router_node

        with patch("oncall_bot.nodes.router.structured_output") as mock_so:
            mock_so.return_value = RouteDecision(
                question_type="document", reasoning="프로세스 관련 질문"
            )
            node = create_router_node(settings)
            state: OncallState = {"parsed_message": parsed_message_document}
            result = await node(state)

            assert result["question_type"] == "document"
