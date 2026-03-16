#!/usr/bin/env python3
"""수동 문서 수집 스크립트.

사용법:
    python scripts/ingest.py                    # 전체 수집 (최근 24시간)
    python scripts/ingest.py --hours 168        # 최근 7일간 수집
    python scripts/ingest.py --source confluence # Confluence만 수집
    python scripts/ingest.py --source jira       # Jira만 수집
    python scripts/ingest.py --source slack      # Slack만 수집
"""

import argparse
import asyncio
import logging
import sys
from pathlib import Path

# 프로젝트 루트를 sys.path에 추가
sys.path.insert(0, str(Path(__file__).parent.parent))

from oncall_bot.config import get_settings
from oncall_bot.rag.embeddings import get_embeddings
from oncall_bot.rag.ingestion import ingest_all, ingest_confluence, ingest_jira, ingest_slack
from oncall_bot.rag.vectorstore import get_vectorstore


async def main():
    parser = argparse.ArgumentParser(description="문서 수집 스크립트")
    parser.add_argument("--hours", type=int, default=24, help="수집할 시간 범위 (기본: 24시간)")
    parser.add_argument("--source", choices=["confluence", "jira", "slack", "all"], default="all")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
    )

    settings = get_settings()
    embeddings = get_embeddings(settings)
    vectorstore = get_vectorstore(settings, embeddings)

    if args.source == "confluence":
        count = await ingest_confluence(settings, vectorstore, hours=args.hours)
        print(f"Confluence: {count} chunks ingested")
    elif args.source == "jira":
        count = await ingest_jira(settings, vectorstore, hours=args.hours)
        print(f"Jira: {count} chunks ingested")
    elif args.source == "slack":
        count = await ingest_slack(settings, vectorstore, hours=args.hours)
        print(f"Slack: {count} chunks ingested")
    else:
        result = await ingest_all(settings, vectorstore)
        print(f"Total ingested: {result}")


if __name__ == "__main__":
    asyncio.run(main())
