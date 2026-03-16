"""Worktree 노드 테스트."""

from __future__ import annotations

from unittest.mock import patch

from oncall_bot.state import OncallState, ParsedMessage


class TestPrepareWorktreeNode:
    async def test_uses_local_path_when_configured(self, settings):
        """SERVICE_PROJECT_PATH가 설정되면 로컬 경로를 사용한다."""
        from oncall_bot.nodes.worktree import create_prepare_worktree_node

        node = create_prepare_worktree_node(settings)
        state: OncallState = {
            "parsed_message": ParsedMessage(raw_text="test", content="test"),
        }
        result = await node(state)

        assert result["service_project_path"] == "/tmp/test-project"
        assert "worktree_path" not in result

    async def test_creates_worktree_when_no_local_path(self):
        """SERVICE_PROJECT_PATH가 없으면 worktree를 생성한다."""
        from oncall_bot.config import Settings
        from oncall_bot.nodes.worktree import create_prepare_worktree_node

        settings = Settings(
            anthropic_api_key="",
            service_project_path=None,
            git_repo_url="https://github.com/test/repo",
        )

        with patch("oncall_bot.nodes.worktree._create_worktree", return_value="/tmp/worktree-abc"):
            node = create_prepare_worktree_node(settings)
            state: OncallState = {
                "parsed_message": ParsedMessage(
                    raw_text="v1.0.0 에러", version="v1.0.0", content="에러"
                ),
            }
            result = await node(state)

            assert result["service_project_path"] == "/tmp/worktree-abc"
            assert result["worktree_path"] == "/tmp/worktree-abc"


class TestCleanupWorktreeNode:
    async def test_cleanup_with_worktree(self, settings):
        """worktree가 있으면 정리한다."""
        from oncall_bot.nodes.worktree import create_cleanup_worktree_node

        with patch("oncall_bot.nodes.worktree._cleanup_worktree") as mock_cleanup:
            node = create_cleanup_worktree_node(settings)
            state: OncallState = {
                "parsed_message": ParsedMessage(raw_text="test", content="test"),
                "worktree_path": "/tmp/worktree-xyz",
            }
            await node(state)
            mock_cleanup.assert_called_once_with(settings, "/tmp/worktree-xyz")

    async def test_no_cleanup_without_worktree(self, settings):
        """worktree가 없으면 아무것도 하지 않는다."""
        from oncall_bot.nodes.worktree import create_cleanup_worktree_node

        with patch("oncall_bot.nodes.worktree._cleanup_worktree") as mock_cleanup:
            node = create_cleanup_worktree_node(settings)
            state: OncallState = {
                "parsed_message": ParsedMessage(raw_text="test", content="test"),
            }
            await node(state)
            mock_cleanup.assert_not_called()
