"""Confluence REST API 클라이언트."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup
from markdownify import markdownify

from oncall_bot.config import Settings

logger = logging.getLogger(__name__)


@dataclass
class ConfluenceClient:
    base_url: str
    email: str
    api_token: str
    _client: httpx.AsyncClient | None = None

    @classmethod
    def from_settings(cls, settings: Settings) -> ConfluenceClient:
        return cls(
            base_url=settings.atlassian_base_url.rstrip("/"),
            email=settings.atlassian_email,
            api_token=settings.atlassian_api_token,
        )

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                auth=(self.email, self.api_token),
                headers={"Accept": "application/json"},
                timeout=30.0,
            )
        return self._client

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    async def get_page(self, page_id: str) -> dict:
        """Confluence 페이지 내용 조회."""
        resp = await self.client.get(
            f"/wiki/api/v2/pages/{page_id}",
            params={"body-format": "storage"},
        )
        resp.raise_for_status()
        data = resp.json()

        html_body = data.get("body", {}).get("storage", {}).get("value", "")
        markdown_content = self._html_to_markdown(html_body)
        page_url = f"{self.base_url}/wiki{data.get('_links', {}).get('webui', '')}"

        return {
            "title": data.get("title", ""),
            "content": markdown_content,
            "url": page_url,
            "page_id": page_id,
            "last_modified": data.get("version", {}).get("createdAt", ""),
            "space_id": data.get("spaceId", ""),
        }

    async def search_pages(self, cql: str, max_results: int = 10) -> list[dict]:
        """CQL로 Confluence 페이지 검색."""
        resp = await self.client.get(
            "/wiki/rest/api/content/search",
            params={"cql": cql, "limit": max_results},
        )
        resp.raise_for_status()
        data = resp.json()

        results = []
        for page in data.get("results", []):
            results.append({
                "page_id": page.get("id", ""),
                "title": page.get("title", ""),
                "url": f"{self.base_url}/wiki{page.get('_links', {}).get('webui', '')}",
                "space_key": page.get("space", {}).get("key", ""),
            })
        return results

    async def get_pages_updated_since(self, hours: int = 24, max_results: int = 50) -> list[dict]:
        """최근 업데이트된 페이지 목록 (증분 동기화용)."""
        cql = f'type=page AND lastModified >= now("-{hours}h") ORDER BY lastModified DESC'
        return await self.search_pages(cql, max_results=max_results)

    @staticmethod
    def _html_to_markdown(html: str) -> str:
        """Confluence HTML을 Markdown으로 변환."""
        if not html:
            return ""
        soup = BeautifulSoup(html, "html.parser")
        # Confluence 매크로 제거
        for macro in soup.find_all("ac:structured-macro"):
            macro.decompose()
        md = markdownify(str(soup), heading_style="ATX", strip=["img"])
        # 과도한 빈 줄 정리
        md = re.sub(r"\n{3,}", "\n\n", md)
        return md.strip()
