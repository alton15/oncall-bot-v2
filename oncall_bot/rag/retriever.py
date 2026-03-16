"""하이브리드 검색: BM25 + 벡터."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from langchain_chroma import Chroma
from langchain_community.retrievers import BM25Retriever
from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever


class EnsembleRetriever(BaseRetriever):
    """BM25 + 벡터 검색을 가중 결합하는 경량 앙상블 retriever."""

    retrievers: list[BaseRetriever]
    weights: list[float]
    k: int = 5

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun | None = None
    ) -> list[Document]:
        all_results: list[list[Document]] = []
        for retriever in self.retrievers:
            docs = retriever.invoke(query)
            all_results.append(docs)
        return self._weighted_reciprocal_rank(all_results)

    async def _aget_relevant_documents(
        self, query: str, *, run_manager: Any = None
    ) -> list[Document]:
        import asyncio

        tasks = [retriever.ainvoke(query) for retriever in self.retrievers]
        all_results = await asyncio.gather(*tasks)
        return self._weighted_reciprocal_rank(list(all_results))

    def _weighted_reciprocal_rank(
        self, doc_lists: list[list[Document]]
    ) -> list[Document]:
        """Weighted Reciprocal Rank Fusion으로 문서 순위를 결합한다."""
        rrf_constant = 60
        scores: dict[str, float] = defaultdict(float)
        doc_map: dict[str, Document] = {}

        for docs, weight in zip(doc_lists, self.weights):
            for rank, doc in enumerate(docs):
                doc_id = doc.page_content[:200]
                scores[doc_id] += weight / (rrf_constant + rank + 1)
                doc_map[doc_id] = doc

        sorted_ids = sorted(scores, key=lambda x: scores[x], reverse=True)
        return [doc_map[doc_id] for doc_id in sorted_ids[: self.k]]


def get_hybrid_retriever(
    vectorstore: Chroma,
    k: int = 5,
    bm25_weight: float = 0.4,
    vector_weight: float = 0.6,
) -> BaseRetriever:
    """BM25 + 벡터 하이브리드 검색 retriever를 생성한다.

    BM25는 정확한 키워드 매칭(Jira 티켓 번호, 에러 메시지 등)에 강하고,
    벡터 검색은 의미적 유사성에 강하다.
    """
    vector_retriever = vectorstore.as_retriever(search_kwargs={"k": k})

    # BM25 retriever는 인메모리에 전체 문서를 로드해야 함
    # ChromaDB에서 모든 문서를 가져와서 BM25 인덱스를 구축
    all_docs = _load_all_docs_from_chroma(vectorstore)

    if not all_docs:
        # 문서가 없으면 벡터 검색만 반환
        return vector_retriever

    bm25_retriever = BM25Retriever.from_documents(all_docs, k=k)

    return EnsembleRetriever(
        retrievers=[bm25_retriever, vector_retriever],
        weights=[bm25_weight, vector_weight],
        k=k,
    )


def _load_all_docs_from_chroma(vectorstore: Chroma) -> list[Document]:
    """ChromaDB에서 BM25 인덱스 구축을 위한 전체 문서를 로드한다."""
    try:
        result = vectorstore.get(include=["documents", "metadatas"])
        docs = []
        documents = result.get("documents") or []
        metadatas = result.get("metadatas") or []
        for doc_text, meta in zip(documents, metadatas):
            if doc_text:
                docs.append(Document(page_content=doc_text, metadata=meta or {}))
        return docs
    except Exception:
        return []
