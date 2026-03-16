"""RAG Retriever 노드 테스트."""

from __future__ import annotations

from unittest.mock import AsyncMock

from langchain_core.documents import Document

from oncall_bot.nodes.rag_retriever import create_rag_retriever_node
from oncall_bot.state import OncallState


class TestRAGRetrieverNode:
    async def test_retrieves_documents(self, parsed_message_document):
        """벡터 검색으로 문서를 반환한다."""
        mock_retriever = AsyncMock()
        mock_retriever.ainvoke = AsyncMock(return_value=[
            Document(
                page_content="배포는 Jenkins를 통해 수행됩니다.",
                metadata={"title": "배포 가이드", "url": "https://wiki/deploy"},
            ),
            Document(
                page_content="develop 브랜치에 머지하면 자동 배포됩니다.",
                metadata={"title": "CI/CD 가이드", "url": "https://wiki/cicd"},
            ),
        ])

        node = create_rag_retriever_node(mock_retriever)
        state: OncallState = {"parsed_message": parsed_message_document}
        result = await node(state)

        rag = result["rag_result"]
        assert len(rag.retrieved_chunks) == 2
        assert "배포" in rag.retrieved_chunks[0].content
        assert len(rag.source_pages) == 2

    async def test_empty_results(self, parsed_message_document):
        """검색 결과가 없을 때 빈 RAGResult를 반환한다."""
        mock_retriever = AsyncMock()
        mock_retriever.ainvoke = AsyncMock(return_value=[])

        node = create_rag_retriever_node(mock_retriever)
        state: OncallState = {"parsed_message": parsed_message_document}
        result = await node(state)

        rag = result["rag_result"]
        assert len(rag.retrieved_chunks) == 0
        assert len(rag.source_pages) == 0

    async def test_retrieval_error_returns_empty(self, parsed_message_document):
        """검색 실패 시 빈 RAGResult를 반환한다."""
        mock_retriever = AsyncMock()
        mock_retriever.ainvoke = AsyncMock(side_effect=Exception("Connection failed"))

        node = create_rag_retriever_node(mock_retriever)
        state: OncallState = {"parsed_message": parsed_message_document}
        result = await node(state)

        rag = result["rag_result"]
        assert len(rag.retrieved_chunks) == 0
