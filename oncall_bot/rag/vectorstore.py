"""ChromaDB 벡터 스토어 관리."""

from __future__ import annotations

from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from oncall_bot.config import Settings


def get_vectorstore(settings: Settings, embeddings: Embeddings) -> Chroma:
    """ChromaDB 벡터 스토어 인스턴스를 반환한다."""
    return Chroma(
        collection_name="oncall_docs",
        embedding_function=embeddings,
        persist_directory=settings.chroma_persist_dir,
    )
