"""코드 검색 도구: ripgrep 서브프로세스 + Python file I/O."""

from __future__ import annotations

import asyncio
import glob as globmod
from pathlib import Path

from claude_agent_sdk import create_sdk_mcp_server, tool


async def grep_code(pattern: str, path: str, file_glob: str = "**/*.ts") -> str:
    """ripgrep으로 코드베이스에서 패턴을 검색한다."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "rg",
            "--no-heading",
            "-n",
            "--max-count",
            "20",
            "--glob",
            file_glob,
            "--glob",
            "!**/node_modules/**",
            "--glob",
            "!**/.git/**",
            "--glob",
            "!**/frontend/**",
            pattern,
            path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
        output = stdout.decode("utf-8", errors="replace")
        if not output.strip():
            return f"패턴 '{pattern}'에 대한 검색 결과가 없습니다."
        # 결과가 너무 길면 잘라서 반환
        lines = output.strip().split("\n")
        if len(lines) > 50:
            return "\n".join(lines[:50]) + f"\n... (총 {len(lines)}개 결과 중 50개만 표시)"
        return output.strip()
    except TimeoutError:
        return "검색 시간이 초과되었습니다 (30초)."
    except FileNotFoundError:
        return "ripgrep(rg)이 설치되어 있지 않습니다. 'brew install ripgrep'으로 설치하세요."


async def read_file(file_path: str, start_line: int = 1, end_line: int = 50) -> str:
    """파일의 특정 라인 구간을 읽는다."""
    try:
        p = Path(file_path)
        if not p.exists():
            return f"파일을 찾을 수 없습니다: {file_path}"
        if not p.is_file():
            return f"파일이 아닙니다: {file_path}"

        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        total = len(lines)

        start_idx = max(0, start_line - 1)
        end_idx = min(total, end_line)
        selected = lines[start_idx:end_idx]

        numbered = [f"{i + start_line}: {line}" for i, line in enumerate(selected)]
        header = f"# {file_path} (lines {start_line}-{end_idx} of {total})"
        return header + "\n" + "\n".join(numbered)
    except Exception as e:
        return f"파일 읽기 오류: {e}"


async def list_files(path: str, pattern: str = "**/*.ts") -> str:
    """디렉토리의 파일 목록을 glob 패턴으로 조회한다."""
    try:
        base = Path(path)
        if not base.exists():
            return f"디렉토리를 찾을 수 없습니다: {path}"

        matches = sorted(globmod.glob(str(base / pattern), recursive=True))
        # node_modules, .git, frontend 제외
        exclude = {"node_modules", ".git", "frontend"}
        filtered = [
            m
            for m in matches
            if not any(ex in m.split("/") for ex in exclude)
        ]

        if not filtered:
            return f"패턴 '{pattern}'에 해당하는 파일이 없습니다."

        # 상대 경로로 변환
        rel = [str(Path(m).relative_to(base)) for m in filtered]
        if len(rel) > 100:
            return "\n".join(rel[:100]) + f"\n... (총 {len(rel)}개 중 100개만 표시)"
        return "\n".join(rel)
    except Exception as e:
        return f"파일 목록 조회 오류: {e}"


# --- Claude Agent SDK MCP tool wrappers ---


@tool(
    "grep_code",
    "ripgrep으로 코드베이스에서 패턴을 검색한다.",
    {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "검색할 정규식 패턴"},
            "path": {"type": "string", "description": "검색 대상 디렉토리 경로"},
            "file_glob": {
                "type": "string",
                "description": "파일 필터 glob 패턴 (기본: **/*.ts)",
            },
        },
        "required": ["pattern", "path"],
    },
)
async def sdk_grep_code(args):
    result = await grep_code(args["pattern"], args["path"], args.get("file_glob", "**/*.ts"))
    return {"content": [{"type": "text", "text": result}]}


@tool(
    "read_file",
    "파일의 특정 라인 구간을 읽는다.",
    {
        "type": "object",
        "properties": {
            "file_path": {"type": "string", "description": "읽을 파일의 절대 경로"},
            "start_line": {"type": "integer", "description": "시작 라인 번호 (1부터 시작)"},
            "end_line": {"type": "integer", "description": "끝 라인 번호 (포함)"},
        },
        "required": ["file_path"],
    },
)
async def sdk_read_file(args):
    result = await read_file(args["file_path"], args.get("start_line", 1), args.get("end_line", 50))
    return {"content": [{"type": "text", "text": result}]}


@tool(
    "list_files",
    "디렉토리의 파일 목록을 glob 패턴으로 조회한다.",
    {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "검색 대상 디렉토리 경로"},
            "pattern": {"type": "string", "description": "glob 패턴 (기본: **/*.ts)"},
        },
        "required": ["path"],
    },
)
async def sdk_list_files(args):
    result = await list_files(args["path"], args.get("pattern", "**/*.ts"))
    return {"content": [{"type": "text", "text": result}]}


def create_code_search_server():
    """코드 검색 MCP 서버를 생성한다."""
    return create_sdk_mcp_server(
        "code_search",
        tools=[sdk_grep_code, sdk_read_file, sdk_list_files],
    )
