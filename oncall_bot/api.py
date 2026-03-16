"""FastAPI 서버 — Slack TS Bolt.js에서 HTTP POST로 호출."""

from __future__ import annotations

import logging
import re
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from oncall_bot.config import get_settings
from oncall_bot.graph import build_graph
from oncall_bot.rag.embeddings import get_embeddings
from oncall_bot.rag.ingestion import ingest_all
from oncall_bot.rag.retriever import get_hybrid_retriever
from oncall_bot.rag.vectorstore import get_vectorstore
from oncall_bot.state import ParsedMessage

logger = logging.getLogger(__name__)

# --- Global state ---
_graph = None
_settings = None
_vectorstore = None
_start_time = time.time()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """앱 시작/종료 라이프사이클."""
    global _graph, _settings, _vectorstore

    _settings = get_settings()

    # 로깅 설정
    logging.basicConfig(
        level=getattr(logging, _settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
    )

    # LangSmith 설정
    if _settings.langsmith_api_key:
        import os
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGCHAIN_API_KEY"] = _settings.langsmith_api_key
        if _settings.langsmith_project:
            os.environ["LANGCHAIN_PROJECT"] = _settings.langsmith_project

    # RAG 초기화 (ChromaDB + 임베딩)
    retriever = None
    try:
        embeddings = get_embeddings(_settings)
        _vectorstore = get_vectorstore(_settings, embeddings)
        retriever = get_hybrid_retriever(_vectorstore)
        logger.info("RAG retriever initialized")
    except Exception as e:
        logger.warning(f"RAG initialization failed, running without RAG: {e}")

    # 그래프 빌드
    _graph = build_graph(_settings, retriever)
    logger.info("LangGraph pipeline compiled")

    # APScheduler 설정 (옵션)
    scheduler = None
    if _settings.atlassian_base_url or _settings.slack_bot_token:
        try:
            from apscheduler.schedulers.asyncio import AsyncIOScheduler

            scheduler = AsyncIOScheduler()
            if _settings.atlassian_base_url:
                scheduler.add_job(
                    _scheduled_ingest,
                    "interval",
                    hours=_settings.confluence_ingest_interval_hours,
                    id="confluence_ingest",
                )
            if _settings.slack_bot_token and _settings.slack_ingest_channels:
                scheduler.add_job(
                    _scheduled_ingest,
                    "interval",
                    hours=_settings.slack_ingest_interval_hours,
                    id="slack_ingest",
                )
            scheduler.start()
            logger.info("Ingestion scheduler started")
        except Exception as e:
            logger.warning(f"Scheduler setup failed: {e}")

    yield

    if scheduler:
        scheduler.shutdown()


async def _scheduled_ingest():
    """스케줄된 문서 수집."""
    if _settings and _vectorstore:
        try:
            result = await ingest_all(_settings, _vectorstore)
            logger.info(f"Scheduled ingestion complete: {result}")
        except Exception as e:
            logger.error(f"Scheduled ingestion failed: {e}")


app = FastAPI(title="Oncall Bot V2", lifespan=lifespan)


# --- Request/Response Models ---


class AnalyzeRequest(BaseModel):
    text: str
    version: str | None = None
    jira_tickets: list[str] | None = None


class AnalyzeResponse(BaseModel):
    slack_message: str
    question_type: str | None = None
    error: str | None = None


class IngestResponse(BaseModel):
    confluence_chunks: int
    jira_chunks: int
    slack_chunks: int = 0


class HealthResponse(BaseModel):
    status: str
    uptime_seconds: int


# --- Endpoints ---


@app.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(
        status="ok",
        uptime_seconds=int(time.time() - _start_time),
    )


@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze(request: AnalyzeRequest):
    if not _graph:
        raise HTTPException(status_code=503, detail="Graph not initialized")

    parsed = _parse_message(request)

    try:
        result = await _graph.ainvoke({"parsed_message": parsed})
        return AnalyzeResponse(
            slack_message=result.get("slack_message", "응답을 생성하지 못했습니다."),
            question_type=result.get("question_type"),
            error=result.get("error"),
        )
    except Exception as e:
        logger.error(f"Analysis failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/admin/ingest", response_model=IngestResponse)
async def admin_ingest():
    if not _settings or not _vectorstore:
        raise HTTPException(status_code=503, detail="RAG not initialized")

    try:
        result = await ingest_all(_settings, _vectorstore)
        return IngestResponse(**result)
    except Exception as e:
        logger.error(f"Ingestion failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


def _parse_message(request: AnalyzeRequest) -> ParsedMessage:
    """요청을 ParsedMessage로 변환한다 (TS message-parser.ts 로직 포팅)."""
    text = request.text.strip()
    version = request.version
    content = text

    # 버전 태그 추출: v1.2.3 또는 v1.2.3-beta.1
    if not version:
        m = re.match(r"^(v\d+\.\d+\.\d+(?:-[a-zA-Z0-9.]+)?)\s+", text)
        if m:
            version = m.group(1)
            content = text[m.end():]

    # Jira 티켓 번호 추출
    jira_tickets = request.jira_tickets or []
    if not jira_tickets:
        jira_tickets = re.findall(r"[A-Z][A-Z0-9]+-\d+", content)

    return ParsedMessage(
        raw_text=text,
        version=version,
        jira_tickets=jira_tickets,
        content=content,
    )
