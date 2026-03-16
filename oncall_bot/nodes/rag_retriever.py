"""RAG Retriever 노드: 벡터 DB에서 관련 문서 검색."""

from __future__ import annotations

import logging

from langchain_core.retrievers import BaseRetriever

from oncall_bot.state import OncallState, RAGResult, RetrievedChunk

logger = logging.getLogger(__name__)


def create_rag_retriever_node(retriever: BaseRetriever):
    async def rag_retriever_node(state: OncallState) -> dict:
        msg = state["parsed_message"]
        query = msg.content or msg.raw_text

        try:
            docs = await retriever.ainvoke(query)
        except Exception as e:
            logger.warning(f"RAG retrieval failed: {e}")
            return {"rag_result": RAGResult()}

        chunks = []
        source_pages = []
        for doc in docs:
            meta = doc.metadata
            chunks.append(RetrievedChunk(
                content=doc.page_content,
                source=meta.get("url", meta.get("issue_key", "")),
                page_title=meta.get("title", ""),
                metadata=meta,
            ))
            url = meta.get("url", "")
            if url and url not in source_pages:
                source_pages.append(url)

        logger.info(f"RAG retrieved {len(chunks)} chunks from {len(source_pages)} sources")
        return {
            "rag_result": RAGResult(
                retrieved_chunks=chunks,
                source_pages=source_pages,
            )
        }

    return rag_retriever_node
