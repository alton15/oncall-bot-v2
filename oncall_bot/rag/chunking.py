"""문서 청킹 전략."""

from __future__ import annotations

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


def get_confluence_splitter() -> RecursiveCharacterTextSplitter:
    """Confluence 문서용 텍스트 분할기."""
    return RecursiveCharacterTextSplitter(
        separators=["\n## ", "\n### ", "\n\n", "\n", " "],
        chunk_size=1000,
        chunk_overlap=200,
        length_function=len,
    )


def get_jira_splitter() -> RecursiveCharacterTextSplitter:
    """Jira 이슈용 텍스트 분할기. 1500자 초과 시에만 분할."""
    return RecursiveCharacterTextSplitter(
        separators=["\n---\n", "\n\n", "\n", " "],
        chunk_size=1500,
        chunk_overlap=100,
        length_function=len,
    )


def chunk_confluence_page(title: str, content: str, metadata: dict) -> list[Document]:
    """Confluence 페이지를 청크로 분할한다."""
    if not content.strip():
        return []

    splitter = get_confluence_splitter()
    chunks = splitter.split_text(content)

    docs = []
    for i, chunk in enumerate(chunks):
        doc_metadata = {
            **metadata,
            "source_type": "confluence",
            "chunk_index": i,
            "total_chunks": len(chunks),
        }
        docs.append(Document(page_content=chunk, metadata=doc_metadata))
    return docs


def get_slack_splitter() -> RecursiveCharacterTextSplitter:
    """Slack 스레드용 텍스트 분할기. 1500자 초과 시에만 분할."""
    return RecursiveCharacterTextSplitter(
        separators=["\n## ", "\n\n", "\n", " "],
        chunk_size=1500,
        chunk_overlap=100,
        length_function=len,
    )


def chunk_slack_thread(thread_ts: str, combined_text: str, metadata: dict) -> list[Document]:
    """Slack 스레드를 청크로 분할한다. 1500자 이하면 단일 문서."""
    if not combined_text.strip():
        return []

    if len(combined_text) <= 1500:
        return [
            Document(
                page_content=combined_text,
                metadata={
                    **metadata,
                    "source_type": "slack",
                    "chunk_index": 0,
                    "total_chunks": 1,
                },
            )
        ]

    splitter = get_slack_splitter()
    chunks = splitter.split_text(combined_text)

    docs = []
    for i, chunk in enumerate(chunks):
        doc_metadata = {
            **metadata,
            "source_type": "slack",
            "chunk_index": i,
            "total_chunks": len(chunks),
        }
        docs.append(Document(page_content=chunk, metadata=doc_metadata))
    return docs


def chunk_jira_issue(key: str, combined_text: str, metadata: dict) -> list[Document]:
    """Jira 이슈를 청크로 분할한다. 1500자 이하면 단일 문서."""
    if not combined_text.strip():
        return []

    if len(combined_text) <= 1500:
        return [
            Document(
                page_content=combined_text,
                metadata={**metadata, "source_type": "jira", "chunk_index": 0, "total_chunks": 1},
            )
        ]

    splitter = get_jira_splitter()
    chunks = splitter.split_text(combined_text)

    docs = []
    for i, chunk in enumerate(chunks):
        doc_metadata = {
            **metadata,
            "source_type": "jira",
            "chunk_index": i,
            "total_chunks": len(chunks),
        }
        docs.append(Document(page_content=chunk, metadata=doc_metadata))
    return docs
