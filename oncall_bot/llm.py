"""Claude Agent SDK 헬퍼."""

from __future__ import annotations

import json
from typing import TypeVar

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, ResultMessage
from pydantic import BaseModel

from oncall_bot.config import Settings

T = TypeVar("T", bound=BaseModel)


async def generate_text(
    settings: Settings,
    *,
    system: str,
    user_message: str,
    max_turns: int = 1,
) -> str:
    """단순 텍스트 응답을 생성한다."""
    options = ClaudeAgentOptions(
        system_prompt=system,
        model=settings.llm_model,
        permission_mode="bypassPermissions",
        max_turns=max_turns,
    )

    async with ClaudeSDKClient(options=options) as client:
        await client.query(user_message)
        async for message in client.receive_response():
            if isinstance(message, ResultMessage):
                return message.result or ""
    return ""


async def structured_output(
    settings: Settings,
    *,
    schema: type[T],
    system: str,
    user_message: str,
    max_turns: int = 1,
) -> T:
    """Pydantic 모델을 output_format으로 구조화된 출력을 얻는다."""
    json_schema = schema.model_json_schema()

    options = ClaudeAgentOptions(
        system_prompt=system,
        model=settings.llm_model,
        permission_mode="bypassPermissions",
        max_turns=max_turns,
        output_format={"type": "json_schema", "schema": json_schema},
    )

    async with ClaudeSDKClient(options=options) as client:
        await client.query(user_message)
        async for message in client.receive_response():
            if isinstance(message, ResultMessage):
                # structured_output이 있으면 우선 사용
                if message.structured_output is not None:
                    return schema.model_validate(message.structured_output)
                # fallback: result에서 JSON 파싱
                if message.result:
                    return schema.model_validate(json.loads(message.result))

    raise ValueError(f"No structured output received for {schema.__name__}")
