from __future__ import annotations

from typing import Literal, TypedDict

from pydantic import BaseModel, Field

# --- Pydantic models for structured LLM output ---


class ParsedMessage(BaseModel):
    raw_text: str
    version: str | None = None
    jira_tickets: list[str] = Field(default_factory=list)
    content: str = ""


class RouteDecision(BaseModel):
    """Router의 질문 분류 결과."""

    question_type: Literal["code", "document", "hybrid"]
    reasoning: str


class JiraIssue(BaseModel):
    key: str
    title: str
    description: str = ""
    status: str = ""
    comments: str = ""


class ConfluencePage(BaseModel):
    title: str
    content: str
    url: str = ""
    images: list[str] = Field(default_factory=list)


class ContextResult(BaseModel):
    """Context Gatherer의 Jira/Confluence 맥락 수집 결과."""

    summary: str = ""
    jira_issues: list[JiraIssue] = Field(default_factory=list)
    confluence_pages: list[ConfluencePage] = Field(default_factory=list)


class RetrievedChunk(BaseModel):
    content: str
    source: str = ""
    page_title: str = ""
    metadata: dict = Field(default_factory=dict)


class RAGResult(BaseModel):
    """RAG Retriever의 벡터 검색 결과."""

    retrieved_chunks: list[RetrievedChunk] = Field(default_factory=list)
    source_pages: list[str] = Field(default_factory=list)


class CodeReference(BaseModel):
    file: str
    line: int = 0
    snippet: str = ""
    relevance: str = ""


class CodeAnalysisResult(BaseModel):
    """Code Analyzer의 코드 분석 결과."""

    summary: str = ""
    details: str = ""
    references: list[CodeReference] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"


class Suggestion(BaseModel):
    action: str
    file: str = ""
    priority: Literal["high", "medium", "low"] = "medium"


class DiagnosisResult(BaseModel):
    """Issue Diagnoser의 진단 결과."""

    summary: str = ""
    category: Literal["bug", "config", "infra", "data", "dependency", "usage", "unknown"] = (
        "unknown"
    )
    details: str = ""
    root_cause: str = ""
    impact: str = ""
    suggestions: list[Suggestion] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"


# --- LangGraph State ---


class OncallState(TypedDict, total=False):
    # 입력
    parsed_message: ParsedMessage

    # 라우팅
    question_type: Literal["code", "document", "hybrid"]

    # 중간 결과
    context_result: ContextResult | None
    rag_result: RAGResult | None
    code_analysis: CodeAnalysisResult | None
    diagnosis: DiagnosisResult | None

    # 최종 출력
    slack_message: str

    # 메타
    error: str | None
    service_project_path: str | None
    worktree_path: str | None
