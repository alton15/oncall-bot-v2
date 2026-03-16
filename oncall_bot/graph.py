"""LangGraph StateGraph 구성 — 전체 파이프라인 그래프."""

from __future__ import annotations

import logging

from langchain_core.retrievers import BaseRetriever
from langgraph.graph import END, StateGraph

from oncall_bot.config import Settings
from oncall_bot.nodes.code_analyzer import create_code_analyzer_node
from oncall_bot.nodes.context_gatherer import create_context_gatherer_node
from oncall_bot.nodes.general_answerer import create_general_answerer_node
from oncall_bot.nodes.issue_diagnoser import create_issue_diagnoser_node
from oncall_bot.nodes.rag_retriever import create_rag_retriever_node
from oncall_bot.nodes.response_writer import create_response_writer_node
from oncall_bot.nodes.router import create_router_node
from oncall_bot.nodes.worktree import (
    create_cleanup_worktree_node,
    create_prepare_worktree_node,
)
from oncall_bot.state import OncallState

logger = logging.getLogger(__name__)


def build_graph(settings: Settings, retriever: BaseRetriever | None = None):
    """전체 파이프라인 그래프를 생성하고 컴파일한다.

    그래프 토폴로지:
        __start__
            │
            ▼
         [router] ─── question_type 분류
            │
            ├── "code" ────► [prepare_worktree] → [context_gatherer] → [code_analyzer]
            │                     → [issue_diagnoser] → [response_writer] → [cleanup_worktree] → END
            │
            ├── "hybrid" ──► [prepare_worktree] → [context_gatherer] → [rag_retriever]
            │                     → [code_analyzer] → [issue_diagnoser] → [response_writer]
            │                     → [cleanup_worktree] → END
            │
            └── "document" ► [rag_retriever] → [general_answerer] → END
    """
    graph = StateGraph(OncallState)

    # --- 노드 등록 ---
    graph.add_node("router", create_router_node(settings))
    graph.add_node("prepare_worktree", create_prepare_worktree_node(settings))
    graph.add_node("context_gatherer", create_context_gatherer_node(settings))
    graph.add_node("code_analyzer", create_code_analyzer_node(settings))
    graph.add_node("issue_diagnoser", create_issue_diagnoser_node(settings))
    graph.add_node("response_writer", create_response_writer_node(settings))
    graph.add_node("cleanup_worktree", create_cleanup_worktree_node(settings))

    if retriever:
        graph.add_node("rag_retriever", create_rag_retriever_node(retriever))
        graph.add_node("general_answerer", create_general_answerer_node(settings))

    # --- 엣지 구성 ---

    # 시작 → 라우터
    graph.set_entry_point("router")

    # 라우터 → 조건부 분기
    def route_question(state: OncallState) -> str:
        qt = state.get("question_type", "code")
        if qt == "document" and retriever:
            return "document"
        elif qt == "hybrid" and retriever:
            return "hybrid"
        else:
            return "code"

    branches = {
        "code": "prepare_worktree",
        "document": "rag_retriever" if retriever else "prepare_worktree",
        "hybrid": "prepare_worktree",
    }
    graph.add_conditional_edges("router", route_question, branches)

    # === code 경로 ===
    graph.add_edge("prepare_worktree", "context_gatherer")
    graph.add_edge("context_gatherer", "code_analyzer")
    graph.add_edge("code_analyzer", "issue_diagnoser")
    graph.add_edge("issue_diagnoser", "response_writer")
    graph.add_edge("response_writer", "cleanup_worktree")
    graph.add_edge("cleanup_worktree", END)

    # === document 경로 ===
    if retriever:
        graph.add_edge("rag_retriever", "doc_or_hybrid_branch")

        # rag_retriever 이후 분기: document → general_answerer, hybrid → code_analyzer
        def after_rag(state: OncallState) -> str:
            qt = state.get("question_type", "code")
            if qt == "document":
                return "general_answerer"
            else:
                # hybrid: rag 후 code_analyzer로
                return "code_analyzer"

        graph.add_node("doc_or_hybrid_branch", _passthrough)
        graph.add_conditional_edges("doc_or_hybrid_branch", after_rag, {
            "general_answerer": "general_answerer",
            "code_analyzer": "code_analyzer",
        })
        graph.add_edge("general_answerer", END)

    # === hybrid 경로 ===
    # hybrid: worktree → context → rag → code_analyzer → ... → cleanup
    # context_gatherer 이후 분기
    def after_context_gatherer(state: OncallState) -> str:
        qt = state.get("question_type", "code")
        if qt == "hybrid" and retriever:
            return "rag_retriever"
        return "code_analyzer"

    # context_gatherer의 기존 edge를 조건부로 교체
    # 위에서 이미 context_gatherer → code_analyzer edge를 추가했으므로
    # 이를 조건부 edge로 다시 설정해야 함

    # NOTE: LangGraph에서는 같은 노드에 add_edge와 add_conditional_edges를
    # 동시에 사용할 수 없으므로, 전체 그래프를 조건부 edge로 재구성

    return _build_graph_v2(settings, retriever)


def _passthrough(state: OncallState) -> dict:
    """패스쓰루 노드: 상태를 그대로 전달한다."""
    return {}


def _build_graph_v2(settings: Settings, retriever: BaseRetriever | None = None):
    """조건부 edge를 올바르게 처리하는 그래프 구성."""
    graph = StateGraph(OncallState)

    # --- 노드 등록 ---
    graph.add_node("router", create_router_node(settings))
    graph.add_node("prepare_worktree", create_prepare_worktree_node(settings))
    graph.add_node("context_gatherer", create_context_gatherer_node(settings))
    graph.add_node("code_analyzer", create_code_analyzer_node(settings))
    graph.add_node("issue_diagnoser", create_issue_diagnoser_node(settings))
    graph.add_node("response_writer", create_response_writer_node(settings))
    graph.add_node("cleanup_worktree", create_cleanup_worktree_node(settings))

    has_rag = retriever is not None
    if has_rag:
        graph.add_node("rag_retriever", create_rag_retriever_node(retriever))
        graph.add_node("general_answerer", create_general_answerer_node(settings))

    # --- 엣지 구성 ---
    graph.set_entry_point("router")

    # router → 조건부 분기
    def route_question(state: OncallState) -> str:
        qt = state.get("question_type", "code")
        if qt == "document" and has_rag:
            return "document"
        elif qt == "hybrid":
            return "hybrid"
        return "code"

    route_map: dict[str, str] = {
        "code": "prepare_worktree",
        "hybrid": "prepare_worktree",
    }
    if has_rag:
        route_map["document"] = "rag_retriever"
    graph.add_conditional_edges("router", route_question, route_map)

    # prepare_worktree → context_gatherer
    graph.add_edge("prepare_worktree", "context_gatherer")

    # context_gatherer → 조건부 (hybrid면 rag_retriever, 아니면 code_analyzer)
    if has_rag:
        def after_context(state: OncallState) -> str:
            if state.get("question_type") == "hybrid":
                return "rag_retriever"
            return "code_analyzer"

        graph.add_conditional_edges("context_gatherer", after_context, {
            "rag_retriever": "rag_retriever",
            "code_analyzer": "code_analyzer",
        })
    else:
        graph.add_edge("context_gatherer", "code_analyzer")

    # rag_retriever → 조건부 (document면 general_answerer, hybrid면 code_analyzer)
    if has_rag:
        def after_rag(state: OncallState) -> str:
            if state.get("question_type") == "document":
                return "general_answerer"
            return "code_analyzer"

        graph.add_conditional_edges("rag_retriever", after_rag, {
            "general_answerer": "general_answerer",
            "code_analyzer": "code_analyzer",
        })
        graph.add_edge("general_answerer", END)

    # code_analyzer → issue_diagnoser → response_writer → cleanup_worktree → END
    graph.add_edge("code_analyzer", "issue_diagnoser")
    graph.add_edge("issue_diagnoser", "response_writer")
    graph.add_edge("response_writer", "cleanup_worktree")
    graph.add_edge("cleanup_worktree", END)

    return graph.compile()
