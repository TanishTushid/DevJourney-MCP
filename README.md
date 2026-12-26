# DevJourney MCP

> An **MCP (Model Context Protocol)** server that automates your **1001 Days of LeetCode** journey — track daily LeetCode activity in **Asia/Kolkata**, persist submissions and pending questions in **PostgreSQL**, push accepted solutions to a topic-organized **GitHub** repository, and publish multi-day progress updates on **LinkedIn**.

---

## Workflow

![DevJourney MCP Workflow](assets/workflow.png)

1. **You** — Ask your AI agent to check today's LeetCode activity, review pending questions, upload solutions, or prepare a LinkedIn update.
2. **AI Agent** — Selects the appropriate MCP tools and respects approval gates before publishing.
3. **MCP Server** — Fetches read-only LeetCode activity, persists state in PostgreSQL, and integrates with GitHub and LinkedIn.
4. **Output Actions** —
   - **PostgreSQL** — Stores submissions, problems, and independent GitHub/LinkedIn publishing statuses across days.
   - **GitHub** — Checks for duplicates and uploads accepted Python solutions into the matching DSA topic folder.
   - **LinkedIn** — Drafts combined multi-day progress posts (preserving original solve dates) and publishes only after explicit approval.

---

## Features

- **LeetCode Daily Activity Integration** — Read-only GraphQL client with `Asia/Kolkata` date filtering, paginated submission fetching, problem metadata lookup, and authenticated source code retrieval.
- **PostgreSQL + Alembic Persistence** — SQLAlchemy 2.0 models (`problems`, `submissions`, `publishing_history`) with duplicate prevention, `postgres://` URL normalization for Render, and Alembic schema migrations.
- **Multi-Day Pending Questions Queue** — Tracks GitHub and LinkedIn statuses independently across days, preserves original solving dates, and combines unpublished questions into a single LinkedIn draft.
- **GitHub Integration** — Inspect repository metadata, check whether a solution exists (`404`-safe), and upload accepted Python solutions without duplicating existing files.
- **LinkedIn Integration** — Profile/URN lookup, optional image upload, Little Text reserved-character escaping, approval-gated daily post publishing, and post editing/deletion.
- **Dual Transport Support** — Runs locally over `stdio` (`main.py`) or remotely over **Streamable HTTP** (`src/server.py`, ready for Render).

---

## Project Structure

```text
DevJourney MCP/
├── src/
│   ├── server.py                        # MCP server entry point (stdio / Streamable HTTP) & 22 tools
│   ├── github_tool.py                   # GitHub REST API wrapper
│   ├── linkedin_tool.py                 # LinkedIn REST API wrapper
│   ├── leetcode_auth.py                 # LeetCode env credentials & session builder
│   ├── leetcode_client.py               # Read-only LeetCode GraphQL client
│   ├── leetcode_tool.py                 # High-level LeetCode activity facade
│   ├── daily_analyzer.py                # Asia/Kolkata grouping & tag-to-topic mapping
│   ├── database/
│   │   ├── connection.py                # SQLAlchemy 2.0 engine, URL normalization & session scope
│   │   ├── models.py                    # Problem, Submission, PublishingHistory ORM models
│   │   ├── repository.py                # Idempotent persistence & pending queue queries
│   │   └── migrations/                  # Alembic migrations (0001_initial_schema.py)
│   └── services/
│       ├── submission_service.py        # Daily activity fetch, analysis & persistence
│       └── publishing_service.py        # Pending queue, GitHub upload & LinkedIn post workflow
├── tests/
│   ├── test_check_solution_exists.py    # Mocked unit tests for GitHub duplicate checks
│   ├── test_linkedin_posts.py           # Mocked unit tests for LinkedIn edit/delete/escaping
│   ├── test_leetcode.py                 # Mocked unit tests for LeetCode auth/client/tool
│   ├── test_database.py                 # Unit tests for DB models, repository & Alembic
│   ├── test_daily_analyzer.py           # Unit tests for DailyAnalyzer & SubmissionService
│   ├── test_publishing.py               # Unit tests for pending queue, GitHub & LinkedIn automation
│   ├── test_github.py                   # Live integration script - uploads a sample solution
│   └── test_linkedin.py                 # Live integration script - publishes a sample image post
├── assets/
│   ├── leetcode.png                     # Sample screenshot for LinkedIn testing
│   └── workflow.png                     # Workflow architecture diagram
├── alembic.ini                          # Alembic configuration
├── main.py                              # Simple stdio entry point for local MCP clients
├── mcp_config.json                      # Remote MCP client config example
├── .env                                 # Local secrets (git-ignored)
├── .gitignore                           # Excludes .env, .venv, __pycache__, etc.
├── .python-version                      # Python 3.14
├── pyproject.toml                       # Project metadata and dependencies
├── requirements.txt                     # Pip dependency list
└── uv.lock                              # Locked dependency versions
```

---

## Available MCP Tools (22)

### GitHub Tools

| Tool | Parameters | Description |
| :--- | :--- | :--- |
| `get_repo_info` | — | Fetch metadata for the configured LeetCode GitHub repository. |
| `get_repo_structure` | — | List top-level folders and files in the repository branch. |
| `check_solution_exists` | `topic`, `problem_slug` | Read-only check for an existing solution in a topic folder. |
| `upload_solution` | `topic`, `filename`, `content`, `commit_message?` | Create or update a `.py` solution inside its matching DSA topic folder. |
| `upload_pending_solutions_to_github` | `submission_ids?` | Upload pending accepted Python solutions to GitHub, preventing duplicates and updating PostgreSQL. |

### LinkedIn Tools

| Tool | Parameters | Description |
| :--- | :--- | :--- |
| `get_linkedin_profile` | — | Return authenticated user's name, person ID, and author URN. |
| `get_linkedin_member_urn` | — | Return the authenticated member's `urn:li:person:...` identifier. |
| `upload_linkedin_image` | `image_path` | Upload a local image (`JPG`, `JPEG`, `PNG`, `GIF`) and return its image URN. |
| `create_linkedin_post` | `text`, `image_urn?` | Publish a public LinkedIn post (text-only if `image_urn` is omitted). |
| `publish_linkedin_image_post` | `text`, `image_path?` | All-in-one helper: optionally upload an image and publish a text or image post. |
| `edit_linkedin_post` | `post_urn`, `new_text` | Edit the commentary text of an existing LinkedIn post using `PARTIAL_UPDATE`. |
| `delete_linkedin_post` | `post_urn` | Delete an existing LinkedIn post by URN and return a structured success/failure response. |
| `prepare_daily_linkedin_post` | `day_number`, `techniques?`, `submission_ids?` | Generate a combined LinkedIn draft from all pending questions, preserving original solve dates. |
| `publish_daily_linkedin_post` | `text`, `submission_ids`, `approved=False`, `image_path?` | Publish an approved daily LinkedIn post and mark included submissions as published in PostgreSQL. |

### LeetCode, Activity & Persistence Tools

| Tool | Parameters | Description |
| :--- | :--- | :--- |
| `get_leetcode_profile` | `username?` | Fetch public LeetCode profile and solved counts by difficulty. |
| `get_today_submissions` | `target_date?` | Fetch submissions for today (or `YYYY-MM-DD`) in `Asia/Kolkata`. |
| `get_submission_details` | `submission_id` | Retrieve problem metadata, difficulty, tags, language, and status for a submission. |
| `get_submission_code` | `submission_id` | Retrieve submitted source code when authenticated access permits. |
| `analyze_daily_activity` | `target_date?`, `fetch_details=True` | Fetch `Asia/Kolkata` submissions, group by problem, persist new rows in PostgreSQL, and list pending items. |
| `get_pending_questions` | `platform?` | List unpublished accepted questions across days (`github`, `linkedin`, or all), preserving original solve dates. |
| `mark_questions_published` | `submission_ids`, `platform`, `linkedin_post_id?` | Mark submissions as published on `github`, `linkedin`, or `both` in PostgreSQL. |
| `get_coding_history` | `limit=50`, `offset=0` | Retrieve paginated submission and publishing history from PostgreSQL. |

---

## Setup & Installation

### Prerequisites

- **Python 3.14+**
- **PostgreSQL** database (e.g., Render Managed PostgreSQL)
- **LeetCode** username and browser session cookies (`LEETCODE_SESSION`, `csrftoken`)
- **GitHub Personal Access Token** with repository contents read/write permission
- **LinkedIn OAuth 2.0 Access Token** with `openid`, `profile`, and `w_member_social` scopes

### Install Dependencies

Using **`uv`** (recommended):

```bash
uv sync
```

Or using **`pip`**:

```bash
pip install -r requirements.txt
```

### Configure Environment Variables

Create a `.env` file in the project root for local runs:

```env
# PostgreSQL Configuration
DATABASE_URL=postgresql://user:password@host:5432/devjourney

# LeetCode Configuration
LEETCODE_USERNAME=your_leetcode_username
LEETCODE_SESSION=your_leetcode_session_cookie
LEETCODE_CSRF_TOKEN=your_leetcode_csrftoken

# GitHub Configuration
GITHUB_TOKEN=your_github_personal_access_token
GITHUB_USERNAME=your_github_username
GITHUB_REPO=your_repo_name
GITHUB_BRANCH=main

# LinkedIn Configuration
LINKEDIN_VERSION=YYYYMM
LINKEDIN_CLIENT_ID=your_linkedin_client_id
LINKEDIN_CLIENT_SECRET=your_linkedin_client_secret
LINKEDIN_ACCESS_TOKEN=your_linkedin_access_token

# Optional HTTP Server Configuration (used by src/server.py)
MCP_TRANSPORT=streamable-http
HOST=0.0.0.0
PORT=8000
MCP_HTTP_PATH=/mcp
```

> **Note:** `DATABASE_URL` URLs beginning with `postgres://` or `postgresql://` are automatically normalized to `postgresql+psycopg://` for SQLAlchemy 2.0.

### Initialize / Migrate Database

```bash
alembic upgrade head
```

---

## Render Deployment

1. Create a **PostgreSQL** instance on Render and copy its **Internal Database URL** into your Web Service's `DATABASE_URL` environment variable.
2. Set all required environment variables in **Render Dashboard -> Service -> Environment**:
   - `DATABASE_URL`
   - `LEETCODE_USERNAME`, `LEETCODE_SESSION`, `LEETCODE_CSRF_TOKEN`
   - `GITHUB_TOKEN`, `GITHUB_USERNAME`, `GITHUB_REPO`, `GITHUB_BRANCH`
   - `LINKEDIN_ACCESS_TOKEN`, `LINKEDIN_VERSION`
   - `MCP_TRANSPORT=streamable-http`, `MCP_HTTP_PATH=/mcp`
3. Configure Render commands:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `alembic upgrade head && python src/server.py`

---

## Running Locally

### Local (`stdio` transport)

```bash
python main.py
```

### Remote / Streamable HTTP (`src/server.py`)

```bash
python src/server.py
```

---

## Testing

### Unit Tests (Mocked / Safe)

```bash
python -m unittest tests/test_check_solution_exists.py tests/test_linkedin_posts.py tests/test_leetcode.py tests/test_database.py tests/test_daily_analyzer.py tests/test_publishing.py -v
```

### Live Integration Scripts

> **Caution:** `tests/test_github.py` and `tests/test_linkedin.py` perform live writes (uploading a file to GitHub or publishing a public LinkedIn post).

---

## Security Notes

- Keep `.env` in `.gitignore` — **never** commit tokens, cookies, or database URLs.
- Never log `LEETCODE_SESSION`, `LEETCODE_CSRF_TOKEN`, or access tokens.
- Rotate LeetCode session cookies and API tokens if they expire or are exposed.
- Log diagnostics to `stderr` (never `print()` to `stdout`) so `stdio` remains clean for MCP protocol traffic.
