"""Jira 증분 문서 로더."""

from __future__ import annotations

import logging

from langchain_core.documents import Document

from oncall_bot.rag.chunking import chunk_jira_issue
from oncall_bot.tools.jira import JiraClient

logger = logging.getLogger(__name__)


class JiraIncrementalLoader:
    """Jira에서 증분으로 이슈를 수집하여 청크로 분할한다."""

    def __init__(self, client: JiraClient):
        self.client = client

    async def load(self, hours: int = 24, max_issues: int = 50) -> list[Document]:
        """최근 업데이트된 Jira 이슈를 로드한다."""
        logger.info(f"Loading Jira issues updated in last {hours} hours...")

        jql = f'updated >= "-{hours}h" ORDER BY updated DESC'
        issues = await self.client.search_issues(jql, max_results=max_issues)
        logger.info(f"Found {len(issues)} updated issues")

        all_docs: list[Document] = []
        for issue_info in issues:
            try:
                issue = await self.client.get_issue(issue_info["key"])
                combined_text = (
                    f"# {issue['title']}\n\n"
                    f"**Status**: {issue['status']}\n\n"
                    f"## Description\n{issue['description']}\n\n"
                    f"## Comments\n{issue['comments']}"
                )
                metadata = {
                    "issue_key": issue["key"],
                    "title": issue["title"],
                    "status": issue["status"],
                    "priority": issue.get("priority", ""),
                }
                docs = chunk_jira_issue(issue["key"], combined_text, metadata)
                all_docs.extend(docs)
                logger.debug(f"  {issue['key']}: {len(docs)} chunks")
            except Exception as e:
                logger.warning(f"Failed to load issue {issue_info.get('key')}: {e}")
                continue

        logger.info(f"Total Jira chunks: {len(all_docs)}")
        return all_docs
