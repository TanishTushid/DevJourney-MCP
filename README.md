# DevJourney MCP

> An **MCP (Model Context Protocol)** server that automates your coding journey — check and push **LeetCode Python solutions** directly to a topic-organized **GitHub** repository, and share accepted submissions (with optional screenshots) on **LinkedIn**.

---

## Workflow

![DevJourney MCP Workflow](assets/workflow.png)

1. **You** — Paste your code along with the problem details.
2. **AI Agent** — Understands your request and analyzes the code.
3. **MCP Server** — Calls the appropriate tools based on the request.
4. **Output Actions** —
   - **GitHub** — Check for existing solutions and upload new or updated code into the matching DSA topic folder.
   - **LinkedIn** — Prepare and publish a progress post with an optional submission screenshot.

---

## Features

- **GitHub Integration** — Inspect repository metadata, list folders/files, check whether a solution already exists (`404`-safe, case/hyphen-insensitive folder & slug normalization), and create or update Python LeetCode solutions inside their matching DSA folder.
- **LinkedIn Integration** — Fetch your authenticated profile and member URN, optionally upload screenshots (`JPG`, `JPEG`, `PNG`, `GIF`), publish text-only or image posts, and edit or delete existing posts.
- **Dual Transport Support** — Runs locally over `stdio` (via `main.py`) or remotely over **Streamable HTTP** (via `src/server.py`, ready for Render deployment).
- **Env-Driven Configuration** — Loads credentials lazily and safely from the project root `.env` file or host environment variables.
- **Structured Error Logging** — Logs tracebacks to `stderr` so `stdio` stays clean and remote hosts (like Render) capture real errors.

---

## Project Structure

```text
DevJourney MCP/
├── src/
│   ├── server.py                    # MCP server entry point (stdio / Streamable HTTP) & tool definitions
│   ├── github_tool.py               # GitHub REST API wrapper
│   └── linkedin_tool.py             # LinkedIn REST API wrapper
├── tests/
│   ├── test_check_solution_exists.py # Mocked unit tests for check_solution_exists
│   ├── test_linkedin_posts.py       # Mocked unit tests for edit/delete LinkedIn posts
│   ├── test_github.py               # Live test script - uploads a sample solution
│   └── test_linkedin.py             # Live test script - publishes a sample image post
├── assets/
│   ├── leetcode.png                 # Sample screenshot for LinkedIn testing
│   └── workflow.png                 # Workflow architecture diagram
├── main.py                          # Simple stdio entry point for local MCP clients
├── mcp_config.json                  # Remote MCP client config example
├── .env                             # Local secrets (git-ignored)
├── .gitignore                       # Excludes .env, .venv, __pycache__, etc.
├── .python-version                  # Python 3.14
├── pyproject.toml                   # Project metadata and dependencies
├── requirements.txt                 # Pip dependency list
└── uv.lock                          # Locked dependency versions
```

---

## Available MCP Tools

### GitHub Tools

| Tool | Parameters | Description |
| :--- | :--- | :--- |
| `get_repo_info` | — | Fetch metadata for the configured LeetCode GitHub repository. |
| `get_repo_structure` | — | List top-level folders and files in the repository branch. |
| `check_solution_exists` | `topic`, `problem_slug` | Read-only check for an existing solution in a topic folder (handles case/hyphen/extension normalization and returns `exists: false` on `404`). |
| `upload_solution` | `topic`, `filename`, `content`, `commit_message?` | Create or update a `.py` solution inside its matching DSA topic folder. |

### LinkedIn Tools

| Tool | Parameters | Description |
| :--- | :--- | :--- |
| `get_linkedin_profile` | — | Return authenticated user's name, person ID, and author URN. |
| `get_linkedin_member_urn` | — | Return the authenticated member's `urn:li:person:...` identifier. |
| `upload_linkedin_image` | `image_path` | Upload a local image (`JPG`, `JPEG`, `PNG`, `GIF`) and return its image URN. |
| `create_linkedin_post` | `text`, `image_urn?` | Publish a public LinkedIn post (text-only if `image_urn` is omitted). |
| `publish_linkedin_image_post` | `text`, `image_path?` | All-in-one helper: optionally upload an image and publish a text or image post. |
| `edit_linkedin_post` | `post_urn`, `new_text` | Edit the commentary text of an existing LinkedIn post using `PARTIAL_UPDATE` (requires API permission on the token). |
| `delete_linkedin_post` | `post_urn` | Delete an existing LinkedIn post by URN and return a structured success/failure response. |

---

## Supported DSA Topics

`upload_solution` and `check_solution_exists` map normalized topic keys to repository folders:

| Topic Key | Repository Folder |
| :--- | :--- |
| `hashing` | `Hashing/` |
| `linked_list` | `Linked_List/` |
| `queue` | `Queue/` |
| `recursion` | `Recursion/` |
| `searching` | `Searching/` |
| `sliding_window` | `Sliding_window/` |
| `two_pointers` | `Two_Pointers/` |
| `matrix` | `matrix/` |
| `sorting` | `sorting/` |
| `stack` | `stack/` |

---

## Setup & Installation

### Prerequisites

- **Python 3.14+**
- A **GitHub Personal Access Token** with repository contents read/write permission
- A **LinkedIn OAuth 2.0 Access Token** with:
  - `openid` and `profile` (for profile/URN lookup)
  - `w_member_social` (for creating posts and uploading images; edit/delete operations still depend on LinkedIn API authorization for your app/token)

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

Create a `.env` file in the project root (for local runs):

```env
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

> **Note:**
> - `GITHUB_REPO` must be the repository name only (not the full URL).
> - `LINKEDIN_VERSION` uses the `YYYYMM` format (e.g., `202611`).
> - When deploying to **Render**, `.env` is git-ignored and is **not** deployed — add the required variables under **Render Dashboard -> Service -> Environment**.

---

## Running the MCP Server

### Local (`stdio` transport)

```bash
python main.py
```

Or with `uv`:

```bash
uv run main.py
```

### Remote / Streamable HTTP (`src/server.py`)

```bash
python src/server.py
```

Or as a Python module:

```bash
python -m src.server
```

Set `MCP_TRANSPORT=stdio` if you want `src/server.py` to run over `stdio` instead of Streamable HTTP.

### MCP Client Configuration

**Remote server (Render / Streamable HTTP):**

```json
{
  "mcpServers": {
    "devjourney-mcp": {
      "url": "https://devjourney-mcp-2.onrender.com/mcp"
    }
  }
}
```

**Local server (`stdio`):**

```json
{
  "mcpServers": {
    "devjourney-mcp": {
      "command": "C:/path/to/DevJourney MCP/.venv/Scripts/python.exe",
      "args": ["C:/path/to/DevJourney MCP/main.py"]
    }
  }
}
```

---

## Testing

### Unit Tests (Mocked / Safe)

```bash
python -m unittest tests/test_check_solution_exists.py tests/test_linkedin_posts.py -v
```

### Read-Only Connectivity Check

```bash
python src/github_tool.py
```

### Live Integration Tests

> **Caution:** `test_github.py` and `test_linkedin.py` are **live integration tests** — running them will actually upload a file to GitHub or publish a public post to LinkedIn.

```bash
# Live upload test (creates/updates Hashing/test_contains_duplicate.py)
python tests/test_github.py

# Live LinkedIn post test (publishes assets/leetcode.png)
python tests/test_linkedin.py
```

---

## Security Notes

- Keep `.env` in `.gitignore` — **never** commit tokens or client secrets.
- Configure secrets in your hosting platform's environment settings (e.g., Render **Environment** tab) instead of committing them.
- Rotate your GitHub and LinkedIn tokens periodically and if they are ever exposed.
- Grant only the minimum required scopes/permissions to your API tokens.
- Log diagnostics to `stderr` (never `print()` to `stdout`) so `stdio` remains reserved for MCP protocol messages.
