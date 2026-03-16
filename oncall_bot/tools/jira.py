"""Jira REST API 클라이언트."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from oncall_bot.config import Settings

logger = logging.getLogger(__name__)


@dataclass
class JiraClient:
    base_url: str
    email: str
    api_token: str
    _client: httpx.AsyncClient | None = None

    @classmethod
    def from_settings(cls, settings: Settings) -> JiraClient:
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

    async def get_issue(self, issue_key: str) -> dict:
        """Jira 이슈 상세 조회."""
        resp = await self.client.get(
            f"/rest/api/3/issue/{issue_key}",
            params={"expand": "renderedFields"},
        )
        resp.raise_for_status()
        data = resp.json()

        fields = data.get("fields", {})
        comments_data = fields.get("comment", {}).get("comments", [])
        comments_text = "\n---\n".join(
            f"[{c.get('author', {}).get('displayName', '?')}] "
            f"{self._extract_comment_text(c)}"
            for c in comments_data[-5:]  # 최근 5개 댓글
        )

        return {
            "key": data.get("key", issue_key),
            "title": fields.get("summary", ""),
            "description": self._extract_text(fields.get("description")),
            "status": fields.get("status", {}).get("name", ""),
            "priority": fields.get("priority", {}).get("name", ""),
            "assignee": (
                fields.get("assignee", {}).get("displayName", "")
                if fields.get("assignee")
                else ""
            ),
            "comments": comments_text,
        }

    async def search_issues(self, jql: str, max_results: int = 10) -> list[dict]:
        """JQL로 Jira 이슈 검색."""
        resp = await self.client.get(
            "/rest/api/3/search",
            params={"jql": jql, "maxResults": max_results},
        )
        resp.raise_for_status()
        data = resp.json()

        results = []
        for issue in data.get("issues", []):
            fields = issue.get("fields", {})
            results.append({
                "key": issue.get("key", ""),
                "title": fields.get("summary", ""),
                "description": self._extract_text(fields.get("description")),
                "status": fields.get("status", {}).get("name", ""),
            })
        return results

    @staticmethod
    def _extract_comment_text(comment: dict) -> str:
        """댓글에서 텍스트를 추출한다."""
        body = comment.get("body")
        if isinstance(body, dict):
            try:
                return (
                    body.get("content", [{}])[0]
                    .get("content", [{}])[0]
                    .get("text", "")
                )
            except (IndexError, AttributeError):
                return ""
        return str(body or "")

    @staticmethod
    def _extract_text(doc: dict | None) -> str:
        """Atlassian Document Format에서 텍스트를 추출한다."""
        if not doc or not isinstance(doc, dict):
            return ""
        texts: list[str] = []

        def _walk(node: dict | list) -> None:
            if isinstance(node, list):
                for item in node:
                    _walk(item)
                return
            if isinstance(node, dict):
                if node.get("type") == "text":
                    texts.append(node.get("text", ""))
                for child in node.get("content", []):
                    _walk(child)

        _walk(doc)
        return " ".join(texts)
