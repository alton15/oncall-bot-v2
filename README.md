# oncall-bot-v2

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A LangGraph-based oncall assistant bot with RAG (Retrieval-Augmented Generation) support. It analyzes incoming Slack messages, gathers context from Jira/Confluence, inspects relevant source code via git worktrees, diagnoses issues, and writes structured Slack responses -- all orchestrated through a multi-agent LangGraph pipeline.

[한국어 README](./README.ko.md)

---

## Architecture

### LangGraph Pipeline

```
Slack Message
    |
    v
FastAPI (/analyze)
    |
    v
+--------+     +-------------------+     +---------------+     +-----------------+     +-----------------+
| Router | --> | Prepare Worktree  | --> | Context       | --> | Code Analyzer   | --> | Issue Diagnoser |
+--------+     +-------------------+     | Gatherer      |     | (Claude Agent   |     | (Structured     |
    |                                    | (Jira/Confl.) |     |  SDK + MCP)     |     |  LLM output)    |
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
                                                             +--> Code Analyzer (hybrid path)
```

**Three routing paths:**

| Path       | Description                                                    |
|------------|----------------------------------------------------------------|
| `code`     | Worktree -> Context Gatherer -> Code Analyzer -> Issue Diagnoser -> Response Writer -> Cleanup |
| `document` | RAG Retriever -> General Answerer                              |
| `hybrid`   | Worktree -> Context Gatherer -> RAG Retriever -> Code Analyzer -> Issue Diagnoser -> Response Writer -> Cleanup |

### RAG Pipeline

```
Confluence Pages  --+
Jira Issues       --+--> Loaders --> Chunking --> Embeddings --> ChromaDB
Slack Messages    --+                              (multilingual-e5-large)
                                                        |
                                                        v
                                              Hybrid Retriever
                                            (BM25 + Vector search)
                                          Weighted Reciprocal Rank Fusion
```

---

## Features

- **Multi-agent LangGraph pipeline** with conditional routing (code / document / hybrid paths)
- **RAG support** with ChromaDB vector store and BM25+vector hybrid retrieval (Reciprocal Rank Fusion)
- **Confluence, Jira, and Slack ingestion** with incremental loaders and scheduled re-ingestion
- **Git worktree analysis** -- clones your repo and checks out version-specific branches for accurate code inspection
- **Code analysis via Claude Agent SDK** with MCP-based code search tools (grep, file read, glob)
- **Structured LLM output** using Pydantic schemas for routing decisions, diagnosis results, and more
- **FastAPI server** with `/analyze`, `/health`, and `/admin/ingest` endpoints
- **Configurable timeouts and concurrency** per pipeline node
- **LangSmith tracing** support (optional)

---

## Tech Stack

| Category       | Technology                                                  |
|----------------|-------------------------------------------------------------|
| Orchestration  | LangGraph, LangChain Core                                  |
| LLM            | Claude (via Claude Agent SDK)                               |
| Vector Store   | ChromaDB                                                    |
| Embeddings     | `intfloat/multilingual-e5-large` (HuggingFace)             |
| Retrieval      | BM25 + Vector hybrid (Reciprocal Rank Fusion)               |
| API            | FastAPI, Uvicorn                                            |
| Git            | GitPython (worktree management)                             |
| Integrations   | Slack SDK, Atlassian REST API (Jira + Confluence) via httpx |
| Scheduling     | APScheduler                                                 |
| Config         | Pydantic Settings, python-dotenv                            |

---

## Setup

### Prerequisites

- Python 3.11 or higher
- Git
- A Slack workspace with a bot app configured (for Slack integration)
- Atlassian Cloud account (for Jira/Confluence integration)
- Claude API access (or Claude Code CLI for local development)

### Installation

```bash
# Clone the repository
git clone https://github.com/alton15/oncall-bot-v2.git
cd oncall-bot-v2

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scriptsctivate   # Windows

# Install dependencies
pip install -e ".[dev]"
```

### Environment Variables

Copy the example file and fill in your values:

```bash
cp .env.example .env
```

| Variable                          | Required | Default                          | Description                                                        |
|-----------------------------------|----------|----------------------------------|--------------------------------------------------------------------|
| `ANTHROPIC_API_KEY`               | No       | (empty)                          | Anthropic API key. Not needed if using Claude Code CLI for auth.   |
| `LLM_MODEL`                       | No       | `claude-sonnet-4-20250514`      | Claude model to use for all LLM calls.                             |
| `ATLASSIAN_BASE_URL`              | No       | (empty)                          | Your Atlassian Cloud URL, e.g. `https://your-domain.atlassian.net` |
| `ATLASSIAN_EMAIL`                 | No       | (empty)                          | Email associated with your Atlassian account.                      |
| `ATLASSIAN_API_TOKEN`             | No       | (empty)                          | Atlassian API token (generate from account settings).              |
| `SERVICE_PROJECT_PATH`            | No       | (none)                           | Local path to your service project. Skips git worktree if set.     |
| `GIT_REPO_URL`                    | No       | (empty)                          | Git repo URL for worktree-based code analysis.                     |
| `GIT_BASE_CLONE_PATH`             | No       | `$TMPDIR/oncall-bot-repo`       | Path for the bare git clone.                                       |
| `GIT_WORKTREE_BASE_PATH`          | No       | `$TMPDIR/oncall-bot-worktrees`  | Base directory for temporary git worktrees.                        |
| `GIT_DEFAULT_REF`                 | No       | `develop`                        | Default git ref to check out when no version is specified.         |
| `SLACK_BOT_TOKEN`                 | No       | (empty)                          | Slack Bot User OAuth Token (`xoxb-...`).                           |
| `SLACK_INGEST_CHANNELS`           | No       | `[]`                             | JSON array of Slack channel IDs to ingest messages from.           |
| `SLACK_INGEST_INTERVAL_HOURS`     | No       | `1`                              | How often to re-ingest Slack messages (hours).                     |
| `CHROMA_PERSIST_DIR`              | No       | `./data/chroma`                  | Directory for ChromaDB persistence.                                |
| `EMBEDDING_MODEL`                 | No       | `intfloat/multilingual-e5-large` | HuggingFace embedding model name.                                  |
| `CONFLUENCE_INGEST_INTERVAL_HOURS`| No       | `6`                              | How often to re-ingest Confluence pages (hours).                   |
| `JIRA_INGEST_INTERVAL_HOURS`      | No       | `1`                              | How often to re-ingest Jira issues (hours).                        |
| `LOG_LEVEL`                       | No       | `info`                           | Logging level (`debug`, `info`, `warning`, `error`).               |
| `LANGSMITH_API_KEY`               | No       | (none)                           | LangSmith API key for tracing (optional).                          |
| `LANGSMITH_PROJECT`               | No       | (none)                           | LangSmith project name (optional).                                 |
| `MAX_CONCURRENT_REQUESTS`         | No       | `3`                              | Maximum concurrent requests to the pipeline.                       |
| `TIMEOUT_CONTEXT_GATHERER`        | No       | `180`                            | Timeout in seconds for the Context Gatherer node.                  |
| `TIMEOUT_CODE_ANALYZER`           | No       | `300`                            | Timeout in seconds for the Code Analyzer node.                     |
| `TIMEOUT_ISSUE_DIAGNOSER`         | No       | `120`                            | Timeout in seconds for the Issue Diagnoser node.                   |
| `TIMEOUT_RESPONSE_WRITER`         | No       | `60`                             | Timeout in seconds for the Response Writer node.                   |
| `TIMEOUT_GENERAL_ANSWERER`        | No       | `60`                             | Timeout in seconds for the General Answerer node.                  |

### Slack App Setup

1. Go to [Slack API](https://api.slack.com/apps) and create a new app.
2. Under **OAuth & Permissions**, add the following Bot Token Scopes:
   - `chat:write`
   - `channels:history`
   - `channels:read`
   - `groups:history` (for private channels)
3. Install the app to your workspace and copy the **Bot User OAuth Token** (`xoxb-...`).
4. Set `SLACK_BOT_TOKEN` in your `.env` file.
5. If you want Slack message ingestion for RAG, add channel IDs to `SLACK_INGEST_CHANNELS`.

### Atlassian Setup

1. Go to [Atlassian API Tokens](https://id.atlassian.com/manage-profile/security/api-tokens) and generate an API token.
2. Set the following in your `.env`:
   ```
   ATLASSIAN_BASE_URL=https://your-domain.atlassian.net
   ATLASSIAN_EMAIL=your-email@example.com
   ATLASSIAN_API_TOKEN=your-api-token
   ```

### Git Repository Configuration

The bot can analyze source code in two modes:

**Option 1: Local path (no git worktree)**
```
SERVICE_PROJECT_PATH=/path/to/your/service/project
```
The bot will use this path directly for code analysis. Simpler but always analyzes the current state of the code.

**Option 2: Git worktree mode**
```
GIT_REPO_URL=https://github.com/your-org/your-repo
GIT_DEFAULT_REF=main
```
The bot clones the repo as a bare repository and creates temporary worktrees for version-specific analysis. This allows analyzing code at specific tags or branches (e.g., `v1.2.3`).

### RAG Ingestion

Before using RAG-powered features, ingest documents from your knowledge sources:

```bash
# Ingest all sources (Confluence + Jira + Slack, last 24 hours)
python scripts/ingest.py

# Ingest last 7 days
python scripts/ingest.py --hours 168

# Ingest only from a specific source
python scripts/ingest.py --source confluence
python scripts/ingest.py --source jira
python scripts/ingest.py --source slack
```

Once the server is running, ingestion also runs automatically on a schedule (configurable via `*_INGEST_INTERVAL_HOURS` variables). You can also trigger ingestion manually via the API:

```bash
curl -X POST http://localhost:8000/admin/ingest
```

### Running the Bot

**Development mode (with auto-reload):**

```bash
python scripts/serve.py
```

**Production:**

```bash
uvicorn oncall_bot.api:app --host 0.0.0.0 --port 8000
```

**Send a test request:**

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"text": "v1.2.3 The login API returns 500 error after deployment"}'
```

### Running Tests

```bash
# Run all tests
pytest

# Run with verbose output
pytest -v

# Run a specific test file
pytest tests/test_graph.py
```

---

## Project Structure

```
oncall-bot-v2/
├── oncall_bot/
│   ├── __init__.py
│   ├── api.py                 # FastAPI server (endpoints: /analyze, /health, /admin/ingest)
│   ├── config.py              # Pydantic Settings configuration
│   ├── graph.py               # LangGraph StateGraph pipeline definition
│   ├── llm.py                 # Claude Agent SDK helpers (text generation, structured output)
│   ├── state.py               # Pydantic models and LangGraph TypedDict state
│   ├── nodes/
│   │   ├── router.py          # Routes questions to code/document/hybrid paths
│   │   ├── context_gatherer.py# Fetches Jira issues and Confluence pages via API
│   │   ├── rag_retriever.py   # Retrieves relevant docs from ChromaDB
│   │   ├── code_analyzer.py   # Analyzes code using Claude Agent SDK + MCP tools
│   │   ├── issue_diagnoser.py # Diagnoses root cause with structured output
│   │   ├── response_writer.py # Formats diagnosis into Slack mrkdwn message
│   │   ├── general_answerer.py# Answers document-based questions using RAG context
│   │   └── worktree.py        # Git worktree prepare/cleanup lifecycle
│   ├── prompts/
│   │   ├── common.md          # Shared system prompt
│   │   ├── router.md          # Router classification prompt
│   │   ├── code_analyzer.md   # Code analysis prompt
│   │   ├── issue_diagnoser.md # Diagnosis prompt
│   │   ├── response_writer.md # Response formatting prompt
│   │   └── general_answerer.md# General Q&A prompt
│   ├── rag/
│   │   ├── chunking.py        # Document chunking logic
│   │   ├── embeddings.py      # HuggingFace embedding model loader
│   │   ├── ingestion.py       # Document ingestion orchestrator
│   │   ├── retriever.py       # BM25 + vector hybrid retriever (Ensemble)
│   │   ├── vectorstore.py     # ChromaDB vector store initialization
│   │   └── loaders/
│   │       ├── confluence_loader.py  # Incremental Confluence page loader
│   │       ├── jira_loader.py        # Incremental Jira issue loader
│   │       └── slack_loader.py       # Incremental Slack message loader
│   └── tools/
│       ├── code_search.py     # MCP server for code search (grep, glob, file read)
│       ├── confluence.py      # Confluence REST API client
│       ├── jira.py            # Jira REST API client
│       └── slack.py           # Slack API client
├── scripts/
│   ├── ingest.py              # Manual document ingestion CLI
│   └── serve.py               # Development server launcher
├── tests/
│   ├── conftest.py            # Shared test fixtures
│   ├── test_graph.py          # Pipeline integration tests
│   ├── test_ingestion.py      # RAG ingestion tests
│   ├── test_rag_retriever.py  # RAG retriever tests
│   ├── test_router.py         # Router node tests
│   └── nodes/                 # Per-node unit tests
├── pyproject.toml             # Project metadata and dependencies
├── .env.example               # Environment variable template
└── .gitignore
```

---

## License

MIT
