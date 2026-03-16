# oncall-bot-v2

LangGraph 기반 온콜 어시스턴트 봇으로, RAG(Retrieval-Augmented Generation)를 지원합니다. Slack 메시지를 분석하고, Jira/Confluence에서 컨텍스트를 수집하고, git worktree를 통해 버전별 소스 코드를 검사하고, 이슈를 진단하여 구조화된 Slack 응답을 작성합니다. 이 모든 과정이 멀티 에이전트 LangGraph 파이프라인으로 오케스트레이션됩니다.

[English README](./README.md)

---

## 아키텍처

### LangGraph 파이프라인

```
Slack 메시지
    |
    v
FastAPI (/analyze)
    |
    v
+--------+     +-------------------+     +---------------+     +-----------------+     +-----------------+
| Router | --> | Prepare Worktree  | --> | Context       | --> | Code Analyzer   | --> | Issue Diagnoser |
+--------+     +-------------------+     | Gatherer      |     | (Claude Agent   |     | (구조화된       |
    |                                    | (Jira/Confl.) |     |  SDK + MCP)     |     |  LLM 출력)      |
    |                                    +---------------+     +---------------+--+     +---------+-------+
    |                                          |                                                  |
    |                                          | (hybrid)                                         v
    |                                          v                                      +-----------------+
    |                                    +---------------+                            | Response Writer | --> Slack
    |                                    | RAG Retriever |                            +-----------------+
    |                                    | (ChromaDB)    |---+                                |
    |                                    +---------------+   |                                v
    |                                                        |                      +-----------------+
    |  (document)                                            |                      | Cleanup         |
    +----> [RAG Retriever] --> [General Answerer] --> Slack  |                      | Worktree        |
                                                             |                      +-----------------+
                                                             |
                                                             +--> Code Analyzer (hybrid 경로)
```

**세 가지 라우팅 경로:**

| 경로       | 설명                                                           |
|------------|----------------------------------------------------------------|
| `code`     | Worktree -> Context Gatherer -> Code Analyzer -> Issue Diagnoser -> Response Writer -> Cleanup |
| `document` | RAG Retriever -> General Answerer                              |
| `hybrid`   | Worktree -> Context Gatherer -> RAG Retriever -> Code Analyzer -> Issue Diagnoser -> Response Writer -> Cleanup |

### RAG 파이프라인

```
Confluence 페이지  --+
Jira 이슈          --+--> 로더 --> 청킹 --> 임베딩 --> ChromaDB
Slack 메시지       --+                       (multilingual-e5-large)
                                                  |
                                                  v
                                        하이브리드 리트리버
                                      (BM25 + 벡터 검색)
                                    Weighted Reciprocal Rank Fusion
```

---

## 주요 기능

- **멀티 에이전트 LangGraph 파이프라인** -- 조건부 라우팅 (code / document / hybrid 경로)
- **RAG 지원** -- ChromaDB 벡터 스토어 및 BM25+벡터 하이브리드 검색 (Reciprocal Rank Fusion)
- **Confluence, Jira, Slack 수집** -- 증분 로더 및 스케줄 기반 자동 재수집
- **Git worktree 분석** -- 리포를 클론하여 버전별 브랜치를 체크아웃하여 정확한 코드 검사 수행
- **Claude Agent SDK를 통한 코드 분석** -- MCP 기반 코드 검색 도구 (grep, 파일 읽기, glob)
- **구조화된 LLM 출력** -- Pydantic 스키마를 사용한 라우팅 결정, 진단 결과 등
- **FastAPI 서버** -- `/analyze`, `/health`, `/admin/ingest` 엔드포인트
- **노드별 설정 가능한 타임아웃 및 동시성** 제어
- **LangSmith 트레이싱** 지원 (선택 사항)

---

## 기술 스택

| 카테고리     | 기술                                                        |
|--------------|-------------------------------------------------------------|
| 오케스트레이션 | LangGraph, LangChain Core                                 |
| LLM          | Claude (Claude Agent SDK 경유)                              |
| 벡터 스토어  | ChromaDB                                                    |
| 임베딩       | `intfloat/multilingual-e5-large` (HuggingFace)              |
| 검색         | BM25 + 벡터 하이브리드 (Reciprocal Rank Fusion)              |
| API          | FastAPI, Uvicorn                                            |
| Git          | GitPython (worktree 관리)                                   |
| 연동         | Slack SDK, Atlassian REST API (Jira + Confluence) via httpx |
| 스케줄링     | APScheduler                                                 |
| 설정         | Pydantic Settings, python-dotenv                            |

---

## 설정 가이드

### 사전 요구 사항

- Python 3.11 이상
- Git
- Slack 봇 앱이 구성된 Slack 워크스페이스 (Slack 연동 시)
- Atlassian Cloud 계정 (Jira/Confluence 연동 시)
- Claude API 접근 (또는 로컬 개발을 위한 Claude Code CLI)

### 설치

```bash
# 리포지토리 클론
git clone https://github.com/alton15/oncall-bot-v2.git
cd oncall-bot-v2

# 가상 환경 생성 및 활성화
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows

# 의존성 설치
pip install -e ".[dev]"
```

### 환경 변수

예제 파일을 복사하고 값을 채워넣으세요:

```bash
cp .env.example .env
```

| 변수                              | 필수   | 기본값                           | 설명                                                               |
|-----------------------------------|--------|----------------------------------|--------------------------------------------------------------------|
| `ANTHROPIC_API_KEY`               | 아니오 | (비어 있음)                      | Anthropic API 키. Claude Code CLI로 인증하는 경우 불필요.          |
| `LLM_MODEL`                       | 아니오 | `claude-sonnet-4-20250514`      | 모든 LLM 호출에 사용할 Claude 모델.                                |
| `ATLASSIAN_BASE_URL`              | 아니오 | (비어 있음)                      | Atlassian Cloud URL (예: `https://your-domain.atlassian.net`).     |
| `ATLASSIAN_EMAIL`                 | 아니오 | (비어 있음)                      | Atlassian 계정에 연결된 이메일.                                    |
| `ATLASSIAN_API_TOKEN`             | 아니오 | (비어 있음)                      | Atlassian API 토큰 (계정 설정에서 생성).                           |
| `SERVICE_PROJECT_PATH`            | 아니오 | (없음)                           | 서비스 프로젝트의 로컬 경로. 설정 시 git worktree를 건너뜀.        |
| `GIT_REPO_URL`                    | 아니오 | (비어 있음)                      | worktree 기반 코드 분석을 위한 Git 리포 URL.                       |
| `GIT_BASE_CLONE_PATH`             | 아니오 | `$TMPDIR/oncall-bot-repo`       | bare git 클론 경로.                                                |
| `GIT_WORKTREE_BASE_PATH`          | 아니오 | `$TMPDIR/oncall-bot-worktrees`  | 임시 git worktree 기본 디렉토리.                                   |
| `GIT_DEFAULT_REF`                 | 아니오 | `develop`                        | 버전이 지정되지 않았을 때 체크아웃할 기본 git ref.                  |
| `SLACK_BOT_TOKEN`                 | 아니오 | (비어 있음)                      | Slack Bot User OAuth Token (`xoxb-...`).                           |
| `SLACK_INGEST_CHANNELS`           | 아니오 | `[]`                             | 메시지를 수집할 Slack 채널 ID의 JSON 배열.                         |
| `SLACK_INGEST_INTERVAL_HOURS`     | 아니오 | `1`                              | Slack 메시지 재수집 주기 (시간 단위).                               |
| `CHROMA_PERSIST_DIR`              | 아니오 | `./data/chroma`                  | ChromaDB 영속화 디렉토리.                                          |
| `EMBEDDING_MODEL`                 | 아니오 | `intfloat/multilingual-e5-large` | HuggingFace 임베딩 모델 이름.                                      |
| `CONFLUENCE_INGEST_INTERVAL_HOURS`| 아니오 | `6`                              | Confluence 페이지 재수집 주기 (시간 단위).                          |
| `JIRA_INGEST_INTERVAL_HOURS`      | 아니오 | `1`                              | Jira 이슈 재수집 주기 (시간 단위).                                  |
| `LOG_LEVEL`                       | 아니오 | `info`                           | 로깅 레벨 (`debug`, `info`, `warning`, `error`).                   |
| `LANGSMITH_API_KEY`               | 아니오 | (없음)                           | LangSmith API 키 (트레이싱용, 선택 사항).                          |
| `LANGSMITH_PROJECT`               | 아니오 | (없음)                           | LangSmith 프로젝트 이름 (선택 사항).                               |
| `MAX_CONCURRENT_REQUESTS`         | 아니오 | `3`                              | 파이프라인에 대한 최대 동시 요청 수.                                |
| `TIMEOUT_CONTEXT_GATHERER`        | 아니오 | `180`                            | Context Gatherer 노드 타임아웃 (초).                               |
| `TIMEOUT_CODE_ANALYZER`           | 아니오 | `300`                            | Code Analyzer 노드 타임아웃 (초).                                  |
| `TIMEOUT_ISSUE_DIAGNOSER`         | 아니오 | `120`                            | Issue Diagnoser 노드 타임아웃 (초).                                |
| `TIMEOUT_RESPONSE_WRITER`         | 아니오 | `60`                             | Response Writer 노드 타임아웃 (초).                                |
| `TIMEOUT_GENERAL_ANSWERER`        | 아니오 | `60`                             | General Answerer 노드 타임아웃 (초).                               |

### Slack 앱 설정

1. [Slack API](https://api.slack.com/apps)에서 새 앱을 생성합니다.
2. **OAuth & Permissions**에서 다음 Bot Token Scopes를 추가합니다:
   - `chat:write`
   - `channels:history`
   - `channels:read`
   - `groups:history` (비공개 채널용)
3. 워크스페이스에 앱을 설치하고 **Bot User OAuth Token** (`xoxb-...`)을 복사합니다.
4. `.env` 파일에 `SLACK_BOT_TOKEN`을 설정합니다.
5. RAG를 위한 Slack 메시지 수집이 필요한 경우, `SLACK_INGEST_CHANNELS`에 채널 ID를 추가합니다.

### Atlassian 설정

1. [Atlassian API 토큰](https://id.atlassian.com/manage-profile/security/api-tokens)에서 API 토큰을 생성합니다.
2. `.env`에 다음을 설정합니다:
   ```
   ATLASSIAN_BASE_URL=https://your-domain.atlassian.net
   ATLASSIAN_EMAIL=your-email@example.com
   ATLASSIAN_API_TOKEN=your-api-token
   ```

### Git 리포지토리 설정

봇은 두 가지 모드로 소스 코드를 분석할 수 있습니다:

**옵션 1: 로컬 경로 (git worktree 없음)**
```
SERVICE_PROJECT_PATH=/path/to/your/service/project
```
봇이 이 경로를 직접 사용하여 코드를 분석합니다. 더 간단하지만 항상 현재 상태의 코드를 분석합니다.

**옵션 2: Git worktree 모드**
```
GIT_REPO_URL=https://github.com/your-org/your-repo
GIT_DEFAULT_REF=main
```
봇이 리포를 bare 리포지토리로 클론하고 버전별 분석을 위한 임시 worktree를 생성합니다. 특정 태그나 브랜치(예: `v1.2.3`)의 코드를 분석할 수 있습니다.

### RAG 문서 수집

RAG 기반 기능을 사용하기 전에, 지식 소스에서 문서를 수집해야 합니다:

```bash
# 전체 소스 수집 (Confluence + Jira + Slack, 최근 24시간)
python scripts/ingest.py

# 최근 7일간 수집
python scripts/ingest.py --hours 168

# 특정 소스만 수집
python scripts/ingest.py --source confluence
python scripts/ingest.py --source jira
python scripts/ingest.py --source slack
```

서버가 실행 중이면 스케줄에 따라 자동으로 수집이 진행됩니다 (`*_INGEST_INTERVAL_HOURS` 변수로 설정 가능). API를 통해 수동으로 수집을 트리거할 수도 있습니다:

```bash
curl -X POST http://localhost:8000/admin/ingest
```

### 봇 실행

**개발 모드 (자동 리로드):**

```bash
python scripts/serve.py
```

**프로덕션:**

```bash
uvicorn oncall_bot.api:app --host 0.0.0.0 --port 8000
```

**테스트 요청 보내기:**

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"text": "v1.2.3 배포 후 로그인 API에서 500 에러가 발생합니다"}'
```

### 테스트 실행

```bash
# 전체 테스트 실행
pytest

# 상세 출력으로 실행
pytest -v

# 특정 테스트 파일 실행
pytest tests/test_graph.py
```

---

## 프로젝트 구조

```
oncall-bot-v2/
├── oncall_bot/
│   ├── __init__.py
│   ├── api.py                 # FastAPI 서버 (엔드포인트: /analyze, /health, /admin/ingest)
│   ├── config.py              # Pydantic Settings 설정
│   ├── graph.py               # LangGraph StateGraph 파이프라인 정의
│   ├── llm.py                 # Claude Agent SDK 헬퍼 (텍스트 생성, 구조화 출력)
│   ├── state.py               # Pydantic 모델 및 LangGraph TypedDict 상태
│   ├── nodes/
│   │   ├── router.py          # 질문을 code/document/hybrid 경로로 라우팅
│   │   ├── context_gatherer.py# API를 통해 Jira 이슈 및 Confluence 페이지 가져오기
│   │   ├── rag_retriever.py   # ChromaDB에서 관련 문서 검색
│   │   ├── code_analyzer.py   # Claude Agent SDK + MCP 도구를 사용한 코드 분석
│   │   ├── issue_diagnoser.py # 구조화된 출력으로 근본 원인 진단
│   │   ├── response_writer.py # 진단 결과를 Slack mrkdwn 메시지로 포맷팅
│   │   ├── general_answerer.py# RAG 컨텍스트를 사용한 문서 기반 질문 답변
│   │   └── worktree.py        # Git worktree 준비/정리 라이프사이클
│   ├── prompts/
│   │   ├── common.md          # 공통 시스템 프롬프트
│   │   ├── router.md          # 라우터 분류 프롬프트
│   │   ├── code_analyzer.md   # 코드 분석 프롬프트
│   │   ├── issue_diagnoser.md # 진단 프롬프트
│   │   ├── response_writer.md # 응답 포맷팅 프롬프트
│   │   └── general_answerer.md# 일반 Q&A 프롬프트
│   ├── rag/
│   │   ├── chunking.py        # 문서 청킹 로직
│   │   ├── embeddings.py      # HuggingFace 임베딩 모델 로더
│   │   ├── ingestion.py       # 문서 수집 오케스트레이터
│   │   ├── retriever.py       # BM25 + 벡터 하이브리드 리트리버 (앙상블)
│   │   ├── vectorstore.py     # ChromaDB 벡터 스토어 초기화
│   │   └── loaders/
│   │       ├── confluence_loader.py  # 증분 Confluence 페이지 로더
│   │       ├── jira_loader.py        # 증분 Jira 이슈 로더
│   │       └── slack_loader.py       # 증분 Slack 메시지 로더
│   └── tools/
│       ├── code_search.py     # 코드 검색 MCP 서버 (grep, glob, 파일 읽기)
│       ├── confluence.py      # Confluence REST API 클라이언트
│       ├── jira.py            # Jira REST API 클라이언트
│       └── slack.py           # Slack API 클라이언트
├── scripts/
│   ├── ingest.py              # 수동 문서 수집 CLI
│   └── serve.py               # 개발 서버 실행 스크립트
├── tests/
│   ├── conftest.py            # 공유 테스트 픽스처
│   ├── test_graph.py          # 파이프라인 통합 테스트
│   ├── test_ingestion.py      # RAG 수집 테스트
│   ├── test_rag_retriever.py  # RAG 리트리버 테스트
│   ├── test_router.py         # 라우터 노드 테스트
│   └── nodes/                 # 노드별 단위 테스트
├── pyproject.toml             # 프로젝트 메타데이터 및 의존성
├── .env.example               # 환경 변수 템플릿
└── .gitignore
```

---

## 라이선스

MIT
