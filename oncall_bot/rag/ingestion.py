"""문서 수집 및 인덱싱 로직 + APScheduler 스케줄링."""

from __future__ import annotations

import logging

from langchain_chroma import Chroma
from langchain_core.documents import Document

from oncall_bot.config import Settings
from oncall_bot.rag.loaders.confluence_loader import ConfluenceIncrementalLoader
from oncall_bot.rag.loaders.jira_loader import JiraIncrementalLoader
from oncall_bot.rag.loaders.slack_loader import SlackIncrementalLoader
from oncall_bot.tools.confluence import ConfluenceClient
from oncall_bot.tools.jira import JiraClient
from oncall_bot.tools.slack import SlackClient

logger = logging.getLogger(__name__)


async def ingest_confluence(settings: Settings, vectorstore: Chroma, hours: int = 24) -> int:
    """Confluence 페이지를 수집하여 벡터 스토어에 추가한다."""
    client = ConfluenceClient.from_settings(settings)
    try:
        loader = ConfluenceIncrementalLoader(client)
        docs = await loader.load(hours=hours)
        if docs:
            _upsert_docs(vectorstore, docs, source_type="confluence")
        return len(docs)
    finally:
        await client.close()


async def ingest_jira(settings: Settings, vectorstore: Chroma, hours: int = 24) -> int:
    """Jira 이슈를 수집하여 벡터 스토어에 추가한다."""
    client = JiraClient.from_settings(settings)
    try:
        loader = JiraIncrementalLoader(client)
        docs = await loader.load(hours=hours)
        if docs:
            _upsert_docs(vectorstore, docs, source_type="jira")
        return len(docs)
    finally:
        await client.close()


async def ingest_slack(settings: Settings, vectorstore: Chroma, hours: int = 24) -> int:
    """Slack 메시지를 수집하여 벡터 스토어에 추가한다."""
    if not settings.slack_bot_token or not settings.slack_ingest_channels:
        logger.info("Slack ingestion skipped: no token or channels configured")
        return 0
    client = SlackClient.from_settings(settings)
    try:
        loader = SlackIncrementalLoader(client, channels=settings.slack_ingest_channels)
        docs = await loader.load(hours=hours)
        if docs:
            _upsert_docs(vectorstore, docs, source_type="slack")
        return len(docs)
    finally:
        await client.close()


async def ingest_all(settings: Settings, vectorstore: Chroma) -> dict:
    """모든 소스에서 문서를 수집한다."""
    confluence_count = await ingest_confluence(settings, vectorstore)
    jira_count = await ingest_jira(settings, vectorstore)
    slack_count = await ingest_slack(settings, vectorstore)
    result = {
        "confluence_chunks": confluence_count,
        "jira_chunks": jira_count,
        "slack_chunks": slack_count,
    }
    logger.info(f"Ingestion complete: {result}")
    return result


def _upsert_docs(vectorstore: Chroma, docs: list[Document], source_type: str) -> None:
    """문서를 벡터 스토어에 upsert한다.

    동일 소스의 기존 문서를 삭제하고 새로 추가하는 간단한 전략.
    """
    # 소스별로 page_id / issue_key / thread_ts 기준으로 기존 문서 삭제 후 재추가
    seen_keys: set[str] = set()
    key_field = {
        "confluence": "page_id",
        "jira": "issue_key",
        "slack": "thread_ts",
    }.get(source_type, "")
    for doc in docs:
        key = doc.metadata.get(key_field, "") if key_field else ""
        if key and key not in seen_keys:
            seen_keys.add(key)
            try:
                vectorstore.delete(where={key_field: key})
            except Exception:
                pass  # 없으면 무시

    vectorstore.add_documents(docs)
    logger.info(f"Upserted {len(docs)} {source_type} chunks")
