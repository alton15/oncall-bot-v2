"""임베딩 모델 팩토리."""

from __future__ import annotations

from langchain_core.embeddings import Embeddings
from langchain_huggingface import HuggingFaceEmbeddings

from oncall_bot.config import Settings


def get_embeddings(settings: Settings) -> Embeddings:
    """설정에 따른 임베딩 모델을 반환한다."""
    return HuggingFaceEmbeddings(
        model_name=settings.embedding_model,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )
