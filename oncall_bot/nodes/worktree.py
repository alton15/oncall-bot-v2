"""Git worktree 관리 노드: prepare/cleanup."""

from __future__ import annotations

import logging
import os
import secrets
import shutil
import time

import git

from oncall_bot.config import Settings
from oncall_bot.state import OncallState

logger = logging.getLogger(__name__)


def create_prepare_worktree_node(settings: Settings):
    async def prepare_worktree_node(state: OncallState) -> dict:
        # SERVICE_PROJECT_PATH가 설정되어 있으면 worktree 없이 직접 사용
        if settings.service_project_path:
            logger.info(f"Using local service path: {settings.service_project_path}")
            return {"service_project_path": settings.service_project_path}

        msg = state["parsed_message"]
        ref = msg.version or settings.git_default_ref

        try:
            worktree_path = _create_worktree(settings, ref)
            logger.info(f"Worktree created at {worktree_path} for ref {ref}")
            return {
                "service_project_path": worktree_path,
                "worktree_path": worktree_path,
            }
        except Exception as e:
            logger.error(f"Failed to create worktree for ref {ref}: {e}")
            return {"error": f"버전 {ref}에 대한 worktree 생성 실패: {e}"}

    return prepare_worktree_node


def create_cleanup_worktree_node(settings: Settings):
    async def cleanup_worktree_node(state: OncallState) -> dict:
        worktree_path = state.get("worktree_path")
        if not worktree_path:
            return {}

        try:
            _cleanup_worktree(settings, worktree_path)
            logger.info(f"Worktree cleaned up: {worktree_path}")
        except Exception as e:
            logger.warning(f"Failed to cleanup worktree {worktree_path}: {e}")

        return {}

    return cleanup_worktree_node


def _ensure_base_repo(settings: Settings) -> git.Repo:
    """베어 클론이 존재하는지 확인하고 없으면 생성한다."""
    base_path = settings.git_base_clone_path

    if os.path.exists(base_path):
        repo = git.Repo(base_path)
        try:
            repo.git.fetch("--tags", "--prune")
        except git.GitCommandError as e:
            logger.warning(f"Failed to fetch updates: {e}")
        return repo

    logger.info(f"Cloning bare repo from {settings.git_repo_url}...")
    os.makedirs(os.path.dirname(base_path), exist_ok=True)
    return git.Repo.clone_from(settings.git_repo_url, base_path, bare=True)


def _create_worktree(settings: Settings, ref: str) -> str:
    """Git worktree를 생성한다."""
    repo = _ensure_base_repo(settings)

    timestamp = int(time.time())
    suffix = secrets.token_hex(4)
    worktree_path = os.path.join(settings.git_worktree_base_path, f"{ref}-{timestamp}-{suffix}")
    os.makedirs(settings.git_worktree_base_path, exist_ok=True)

    try:
        repo.git.fetch("--tags", "--prune")
    except git.GitCommandError:
        pass

    repo.git.worktree("add", "--detach", worktree_path, ref)
    return worktree_path


def _cleanup_worktree(settings: Settings, worktree_path: str) -> None:
    """Git worktree를 삭제한다."""
    base_path = settings.git_base_clone_path

    try:
        repo = git.Repo(base_path)
        repo.git.worktree("remove", "--force", worktree_path)
    except Exception:
        # fallback: 디렉토리 직접 삭제
        try:
            shutil.rmtree(worktree_path, ignore_errors=True)
        except Exception:
            pass

    try:
        repo = git.Repo(base_path)
        repo.git.worktree("prune")
    except Exception:
        pass
