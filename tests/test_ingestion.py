"""문서 수집 테스트."""

from __future__ import annotations

from oncall_bot.rag.chunking import chunk_confluence_page, chunk_jira_issue, chunk_slack_thread


class TestChunking:
    def test_confluence_chunking_basic(self):
        """Confluence 페이지를 청크로 분할한다."""
        content = "# 배포 가이드\n\n" + "배포 절차에 대한 설명입니다. " * 100
        metadata = {"page_id": "123", "title": "배포 가이드"}
        docs = chunk_confluence_page("배포 가이드", content, metadata)

        assert len(docs) > 1
        assert all(d.metadata["source_type"] == "confluence" for d in docs)
        assert docs[0].metadata["chunk_index"] == 0

    def test_confluence_empty_content(self):
        """빈 콘텐츠는 빈 리스트를 반환한다."""
        docs = chunk_confluence_page("빈 페이지", "", {})
        assert len(docs) == 0

    def test_jira_short_issue_single_chunk(self):
        """1500자 이하 Jira 이슈는 단일 청크를 반환한다."""
        text = "API 타임아웃 에러가 발생합니다."
        metadata = {"issue_key": "PROJ-123"}
        docs = chunk_jira_issue("PROJ-123", text, metadata)

        assert len(docs) == 1
        assert docs[0].metadata["source_type"] == "jira"
        assert docs[0].metadata["total_chunks"] == 1

    def test_jira_long_issue_multi_chunk(self):
        """1500자 초과 Jira 이슈는 여러 청크로 분할한다."""
        text = "이슈 설명입니다.\n\n" + "상세 내용 " * 500
        metadata = {"issue_key": "PROJ-456"}
        docs = chunk_jira_issue("PROJ-456", text, metadata)

        assert len(docs) > 1
        assert all(d.metadata["source_type"] == "jira" for d in docs)


class TestSlackChunking:
    def test_slack_short_thread_single_chunk(self):
        """1500자 이하 Slack 스레드는 단일 청크를 반환한다."""
        text = "# #general — 홍길동 (2025-02-06 14:30)\n질문이 있습니다."
        metadata = {"channel_id": "C01TEST", "thread_ts": "1234567890.000001"}
        docs = chunk_slack_thread("1234567890.000001", text, metadata)

        assert len(docs) == 1
        assert docs[0].metadata["source_type"] == "slack"
        assert docs[0].metadata["total_chunks"] == 1
        assert docs[0].metadata["thread_ts"] == "1234567890.000001"

    def test_slack_long_thread_multi_chunk(self):
        """1500자 초과 Slack 스레드는 여러 청크로 분할한다."""
        text = "# #general — 홍길동 (2025-02-06 14:30)\n" + "긴 대화 내용입니다. " * 300
        metadata = {"channel_id": "C01TEST", "thread_ts": "1234567890.000002"}
        docs = chunk_slack_thread("1234567890.000002", text, metadata)

        assert len(docs) > 1
        assert all(d.metadata["source_type"] == "slack" for d in docs)
        assert docs[0].metadata["chunk_index"] == 0

    def test_slack_empty_content(self):
        """빈 콘텐츠는 빈 리스트를 반환한다."""
        docs = chunk_slack_thread("1234567890.000003", "", {})
        assert len(docs) == 0

    def test_slack_thread_with_replies(self):
        """스레드 답글이 포함된 문서도 올바르게 청킹된다."""
        text = (
            "# #dev — 김철수 (2025-02-06 14:30)\n"
            "배포 에러가 발생했습니다.\n\n"
            "## Thread\n"
            "**이영희** (14:32): 로그 확인해 보세요.\n"
            "**김철수** (14:35): 확인했습니다. DB 연결 문제였습니다."
        )
        metadata = {"channel_id": "C01TEST", "thread_ts": "1234567890.000004"}
        docs = chunk_slack_thread("1234567890.000004", text, metadata)

        assert len(docs) == 1
        assert "## Thread" in docs[0].page_content
        assert docs[0].metadata["source_type"] == "slack"
