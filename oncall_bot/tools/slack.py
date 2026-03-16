"""Slack Web API 비동기 클라이언트."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from slack_sdk.web.async_client import AsyncWebClient

from oncall_bot.config import Settings

logger = logging.getLogger(__name__)


@dataclass
class SlackClient:
    token: str
    _client: AsyncWebClient | None = None
    _user_cache: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_settings(cls, settings: Settings) -> SlackClient:
        return cls(token=settings.slack_bot_token)

    @property
    def client(self) -> AsyncWebClient:
        if self._client is None:
            self._client = AsyncWebClient(token=self.token)
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            if self._client.session and not self._client.session.closed:
                await self._client.session.close()
            self._client = None

    async def get_channel_messages(
        self, channel: str, hours: int = 24
    ) -> list[dict]:
        """채널의 최근 메시지를 조회한다."""
        oldest = datetime.now(UTC) - timedelta(hours=hours)
        oldest_ts = str(oldest.timestamp())

        messages: list[dict] = []
        cursor = None
        while True:
            kwargs: dict = {
                "channel": channel,
                "oldest": oldest_ts,
                "limit": 200,
            }
            if cursor:
                kwargs["cursor"] = cursor
            resp = await self.client.conversations_history(**kwargs)
            messages.extend(resp.get("messages", []))
            cursor = resp.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break
        return messages

    async def get_thread_replies(
        self, channel: str, thread_ts: str
    ) -> list[dict]:
        """스레드 답글을 조회한다."""
        replies: list[dict] = []
        cursor = None
        while True:
            kwargs: dict = {
                "channel": channel,
                "ts": thread_ts,
                "limit": 200,
            }
            if cursor:
                kwargs["cursor"] = cursor
            resp = await self.client.conversations_replies(**kwargs)
            replies.extend(resp.get("messages", []))
            cursor = resp.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break
        return replies

    async def get_user_name(self, user_id: str) -> str:
        """유저 ID로 표시 이름을 조회한다 (캐싱)."""
        if user_id in self._user_cache:
            return self._user_cache[user_id]
        try:
            resp = await self.client.users_info(user=user_id)
            user = resp.get("user", {})
            name = (
                user.get("profile", {}).get("display_name")
                or user.get("real_name")
                or user_id
            )
            self._user_cache[user_id] = name
            return name
        except Exception:
            self._user_cache[user_id] = user_id
            return user_id

    async def get_channel_name(self, channel_id: str) -> str:
        """채널 ID로 채널 이름을 조회한다."""
        try:
            resp = await self.client.conversations_info(channel=channel_id)
            return resp.get("channel", {}).get("name", channel_id)
        except Exception:
            return channel_id
