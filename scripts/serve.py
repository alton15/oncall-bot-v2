#!/usr/bin/env python3
"""FastAPI 서버 실행 스크립트."""

import uvicorn


def main():
    uvicorn.run(
        "oncall_bot.api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )


if __name__ == "__main__":
    main()
