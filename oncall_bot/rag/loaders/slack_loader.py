"""Slack 증분 문서 로더."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from langchain_core.documents import Document

from oncall_bot.rag.chunking import chunk_slack_thread
from oncall_bot.tools.slack import SlackClient

logger = logging.getLogger(__name__)


class SlackIncrementalLoader:
    """Slack에서 증분으로 스레드를 수집하여 청크로 분할한다."""

    def __init__(self, client: SlackClient, channels: list[str]):
        self.client = client
        self.channels = channels

    async def load(self, hours: int = 24) -> list[Document]:
        """최근 메시지를 채널별로 로드한다."""
        logger.info(f"Loading Slack messages from last {hours} hours...")

        all_docs: list[Document] = []
        for channel_id in self.channels:
            try:
                channel_name = await self.client.get_channel_name(channel_id)
                docs = await self._load_channel(channel_id, channel_name, hours)
                all_docs.extend(docs)
                logger.debug(f"  #{channel_name}: {len(docs)} chunks")
            except Exception as e:
                logger.warning(f"Failed to load channel {channel_id}: {e}")
                continue

        logger.info(f"Total Slack chunks: {len(all_docs)}")
        return all_docs

    async def _load_channel(
        self, channel_id: str, channel_name: str, hours: int
    ) -> list[Document]:
        """단일 채널의 메시지를 로드한다."""
        messages = await self.client.get_channel_messages(channel_id, hours=hours)
        docs: list[Document] = []

        for msg in messages:
            # 봇 메시지 필터링
            if msg.get("subtype") == "bot_message":
                continue

            thread_ts = msg.get("thread_ts") or msg.get("ts", "")
            ts = msg.get("ts", "")

            # 스레드 부모가 아닌 답글은 스킵 (부모 처리 시 함께 수집)
            if msg.get("thread_ts") and msg.get("thread_ts") != msg.get("ts"):
                continue

            try:
                user_name = await self.client.get_user_name(msg.get("user", "unknown"))
                posted_at = self._ts_to_datetime(ts)

                # 스레드 답글 수집
                thread_text = ""
                if msg.get("reply_count", 0) > 0:
                    replies = await self.client.get_thread_replies(channel_id, thread_ts)
                    thread_parts: list[str] = []
                    for reply in replies:
                        # 부모 메시지는 스킵
                        if reply.get("ts") == ts:
                            continue
                        if reply.get("subtype") == "bot_message":
                            continue
                        reply_user = await self.client.get_user_name(
                            reply.get("user", "unknown")
                        )
                        reply_time = self._ts_to_datetime(reply.get("ts", ""))
                        thread_parts.append(
                            f"**{reply_user}** ({reply_time}): {reply.get('text', '')}"
                        )
                    if thread_parts:
                        thread_text = "\n".join(thread_parts)

                # 문서 텍스트 조립
                header = f"# #{channel_name} — {user_name} ({posted_at})"
                body = msg.get("text", "")
                combined = header + "\n" + body
                if thread_text:
                    combined += "\n\n## Thread\n" + thread_text

                metadata = {
                    "channel_id": channel_id,
                    "channel_name": channel_name,
                    "thread_ts": thread_ts,
                    "user": user_name,
                    "posted_at": posted_at,
                }
                chunks = chunk_slack_thread(thread_ts, combined, metadata)
                docs.extend(chunks)
            except Exception as e:
                logger.warning(f"Failed to process message {ts} in #{channel_name}: {e}")
                continue

        return docs

    @staticmethod
    def _ts_to_datetime(ts: str) -> str:
        """Slack 타임스탬프를 읽기 좋은 형식으로 변환한다."""
        try:
            dt = datetime.fromtimestamp(float(ts), tz=UTC)
            return dt.strftime("%Y-%m-%d %H:%M")
        except (ValueError, OSError):
            return ts
