"""Context Gatherer 노드: Jira/Confluence API 직접 호출로 맥락 수집."""

from __future__ import annotations

import logging
import re

from oncall_bot.config import Settings
from oncall_bot.state import ConfluencePage, ContextResult, JiraIssue, OncallState
from oncall_bot.tools.confluence import ConfluenceClient
from oncall_bot.tools.jira import JiraClient

logger = logging.getLogger(__name__)


def create_context_gatherer_node(settings: Settings):
    async def context_gatherer_node(state: OncallState) -> dict:
        msg = state["parsed_message"]
        jira_tickets = msg.jira_tickets

        if not settings.atlassian_base_url:
            logger.warning("Atlassian settings not configured, skipping context gathering")
            return {"context_result": None}

        jira_client = JiraClient.from_settings(settings)
        confluence_client = ConfluenceClient.from_settings(settings)

        try:
            if jira_tickets:
                return await _fetch_specific_tickets(
                    jira_client, confluence_client, jira_tickets
                )
            else:
                return await _search_by_keywords(
                    jira_client, confluence_client, msg.content or msg.raw_text
                )
        except Exception as e:
            logger.warning(f"Context gathering failed: {e}")
            return {"context_result": None}
        finally:
            await jira_client.close()
            await confluence_client.close()

    return context_gatherer_node


async def _fetch_specific_tickets(
    jira_client: JiraClient,
    confluence_client: ConfluenceClient,
    tickets: list[str],
) -> dict:
    """모드 1: 특정 Jira 티켓 조회."""
    jira_issues: list[JiraIssue] = []
    confluence_pages: list[ConfluencePage] = []

    for ticket_key in tickets:
        try:
            issue = await jira_client.get_issue(ticket_key)
            jira_issues.append(JiraIssue(
                key=issue["key"],
                title=issue["title"],
                description=issue["description"],
                status=issue["status"],
                comments=issue["comments"],
            ))

            # 이슈 본문에서 Confluence 링크 추출
            page_ids = _extract_confluence_page_ids(issue["description"] + issue["comments"])
            for page_id in page_ids[:3]:  # 최대 3개
                try:
                    page = await confluence_client.get_page(page_id)
                    confluence_pages.append(ConfluencePage(
                        title=page["title"],
                        content=page["content"][:3000],  # 너무 길면 잘라냄
                        url=page["url"],
                    ))
                except Exception as e:
                    logger.debug(f"Failed to fetch Confluence page {page_id}: {e}")
        except Exception as e:
            logger.warning(f"Failed to fetch Jira issue {ticket_key}: {e}")

    summary = f"{len(jira_issues)}개 Jira 이슈, {len(confluence_pages)}개 Confluence 페이지 수집"
    return {
        "context_result": ContextResult(
            summary=summary,
            jira_issues=jira_issues,
            confluence_pages=confluence_pages,
        )
    }


async def _search_by_keywords(
    jira_client: JiraClient,
    confluence_client: ConfluenceClient,
    question: str,
) -> dict:
    """모드 2: 키워드 검색."""
    jira_issues: list[JiraIssue] = []
    confluence_pages: list[ConfluencePage] = []

    # Jira 검색
    try:
        jql = f'text ~ "{question}" ORDER BY updated DESC'
        results = await jira_client.search_issues(jql, max_results=5)
        for r in results[:3]:
            jira_issues.append(JiraIssue(
                key=r["key"],
                title=r["title"],
                description=r["description"],
                status=r["status"],
            ))
    except Exception as e:
        logger.debug(f"Jira search failed: {e}")

    # Confluence 검색
    try:
        cql = f'type=page AND text~"{question}"'
        results = await confluence_client.search_pages(cql, max_results=5)
        for r in results[:3]:
            try:
                page = await confluence_client.get_page(r["page_id"])
                confluence_pages.append(ConfluencePage(
                    title=page["title"],
                    content=page["content"][:3000],
                    url=page["url"],
                ))
            except Exception:
                pass
    except Exception as e:
        logger.debug(f"Confluence search failed: {e}")

    summary = (
        f"검색 결과: {len(jira_issues)}개 Jira 이슈, "
        f"{len(confluence_pages)}개 Confluence 페이지"
    )
    return {
        "context_result": ContextResult(
            summary=summary,
            jira_issues=jira_issues,
            confluence_pages=confluence_pages,
        )
    }


def _extract_confluence_page_ids(text: str) -> list[str]:
    """텍스트에서 Confluence 페이지 ID를 추출한다."""
    pattern = r"atlassian\.net/wiki/spaces/\w+/pages/(\d+)"
    return list(set(re.findall(pattern, text)))
