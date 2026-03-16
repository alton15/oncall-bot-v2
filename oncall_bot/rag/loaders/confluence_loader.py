"""Confluence 증분 문서 로더."""

from __future__ import annotations

import logging

from langchain_core.documents import Document

from oncall_bot.rag.chunking import chunk_confluence_page
from oncall_bot.tools.confluence import ConfluenceClient

logger = logging.getLogger(__name__)


class ConfluenceIncrementalLoader:
    """Confluence에서 증분으로 페이지를 수집하여 청크로 분할한다."""

    def __init__(self, client: ConfluenceClient):
        self.client = client

    async def load(self, hours: int = 24, max_pages: int = 50) -> list[Document]:
        """최근 업데이트된 Confluence 페이지를 로드한다."""
        logger.info(f"Loading Confluence pages updated in last {hours} hours...")

        pages = await self.client.get_pages_updated_since(hours=hours, max_results=max_pages)
        logger.info(f"Found {len(pages)} updated pages")

        all_docs: list[Document] = []
        for page_info in pages:
            try:
                page = await self.client.get_page(page_info["page_id"])
                metadata = {
                    "page_id": page["page_id"],
                    "title": page["title"],
                    "url": page["url"],
                    "space_id": page.get("space_id", ""),
                    "last_modified": page.get("last_modified", ""),
                }
                docs = chunk_confluence_page(page["title"], page["content"], metadata)
                all_docs.extend(docs)
                logger.debug(f"  {page['title']}: {len(docs)} chunks")
            except Exception as e:
                logger.warning(f"Failed to load page {page_info.get('page_id')}: {e}")
                continue

        logger.info(f"Total Confluence chunks: {len(all_docs)}")
        return all_docs
