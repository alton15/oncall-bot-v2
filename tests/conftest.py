"""테스트 공통 픽스처."""

from __future__ import annotations

import pytest

from oncall_bot.config import Settings
from oncall_bot.state import ParsedMessage


@pytest.fixture
def settings():
    """테스트용 Settings 인스턴스."""
    return Settings(
        anthropic_api_key="",
        atlassian_base_url="https://test.atlassian.net",
        atlassian_email="test@test.com",
        atlassian_api_token="test-token",
        service_project_path="/tmp/test-project",
        chroma_persist_dir="/tmp/test-chroma",
        log_level="debug",
        slack_bot_token="xoxb-test-token",
        slack_ingest_channels=["C01TEST"],
    )


@pytest.fixture
def parsed_message_code():
    """코드 분석용 ParsedMessage."""
    return ParsedMessage(
        raw_text="API 타임아웃 에러 원인",
        content="API 타임아웃 에러 원인",
    )


@pytest.fixture
def parsed_message_document():
    """문서 질문용 ParsedMessage."""
    return ParsedMessage(
        raw_text="배포 프로세스가 어떻게 되나요?",
        content="배포 프로세스가 어떻게 되나요?",
    )


@pytest.fixture
def parsed_message_hybrid():
    """하이브리드 질문용 ParsedMessage."""
    return ParsedMessage(
        raw_text="PROJ-123 왜 500 에러가 나나요?",
        jira_tickets=["PROJ-123"],
        content="PROJ-123 왜 500 에러가 나나요?",
    )
