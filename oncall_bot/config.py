from __future__ import annotations

import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Anthropic (optional — Claude Code CLI handles auth)
    anthropic_api_key: str = ""

    # LLM
    llm_model: str = "claude-sonnet-4-20250514"

    # Atlassian
    atlassian_base_url: str = ""
    atlassian_email: str = ""
    atlassian_api_token: str = ""

    # Git
    service_project_path: str | None = None
    git_repo_url: str = ""
    git_base_clone_path: str = Field(
        default_factory=lambda: os.path.join(os.environ.get("TMPDIR", "/tmp"), "oncall-bot-repo")
    )
    git_worktree_base_path: str = Field(
        default_factory=lambda: os.path.join(
            os.environ.get("TMPDIR", "/tmp"), "oncall-bot-worktrees"
        )
    )
    git_default_ref: str = "develop"

    # RAG
    chroma_persist_dir: str = "./data/chroma"
    embedding_model: str = "intfloat/multilingual-e5-large"

    # Timeouts (seconds)
    timeout_context_gatherer: int = 180
    timeout_code_analyzer: int = 300
    timeout_issue_diagnoser: int = 120
    timeout_response_writer: int = 60
    timeout_general_answerer: int = 60

    # Concurrency
    max_concurrent_requests: int = 3

    # Logging
    log_level: str = "info"

    # LangSmith (optional)
    langsmith_api_key: str | None = None
    langsmith_project: str | None = None

    # Slack
    slack_bot_token: str = ""
    slack_ingest_channels: list[str] = []
    slack_ingest_interval_hours: int = 1

    # Ingestion schedule (hours)
    confluence_ingest_interval_hours: int = 6
    jira_ingest_interval_hours: int = 1

    @property
    def prompts_dir(self) -> Path:
        return Path(__file__).parent / "prompts"


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
