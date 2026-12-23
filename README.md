# DevJourney MCP

> An **MCP (Model Context Protocol)** server that automates your coding journey — push **LeetCode Python solutions** directly to a topic-organized **GitHub** repository and share accepted submissions with screenshots on **LinkedIn**.

---

## Workflow

![DevJourney MCP Workflow](assets/workflow.png)

1. **You** — Paste your code along with the problem details.
2. **AI Agent** — Understands your request and analyzes the code.
3. **MCP Server** — Calls the appropriate tools based on the request.
4. **Output Actions** —
   - **GitHub** — Upload the solution into the matching DSA topic folder.
   - **LinkedIn** — Prepare and publish a progress post with a submission screenshot.

---

## Features

- **GitHub Integration** — Inspect repository metadata, list folders/files, and create or update Python LeetCode solutions inside their matching DSA folder.
- **LinkedIn Integration** — Fetch your authenticated profile and member URN, optionally upload screenshots (`JPG`, `JPEG`, `PNG`, `GIF`), and publish text-only or image posts straight to your feed.
- **MCP Stdio Server** — Connects cleanly to any MCP-compatible AI client via `stdio` transport.
- **Env-Driven Configuration** — Loads credentials safely from the project root `.env` file regardless of working directory.

---

## Project Structure

```text
DevJourney MCP/
├── src/
│   ├── server.py          # MCP server entry point and tool definitions
│   ├── github_tool.py     # GitHub REST API wrapper
│   └── linkedin_tool.py   # LinkedIn REST API wrapper
├── tests/
│   ├── test_github.py     # Live test script - uploads a sample solution
│   └── test_linkedin.py   # Live test script - publishes a sample image post
├── assets/
│   ├── leetcode.png       # Sample screenshot for LinkedIn testing
│   └── workflow.png       # Workflow architecture diagram
├── main.py                # Simple entry point to start the MCP server
├── .env                   # Local secrets (git-ignored)
├── .gitignore             # Excludes .env, .venv, __pycache__, etc.
├── .python-version        # Python 3.14
├── pyproject.toml         # Project metadata and dependencies
├── requirements.txt       # Pip dependency list
└── uv.lock                # Locked dependency versions
```

---

## Available MCP Tools

### GitHub Tools

| Tool | Parameters | Description |
| :--- | :--- | :--- |
| `get_repo_info` | — | Fetch metadata for the configured LeetCode GitHub repository. |
| `get_repo_structure` | — | List top-level folders and files in the repository branch. |
| `upload_solution` | `topic`, `filename`, `content`, `commit_message?` | Create or update a `.py` solution inside its matching DSA topic folder. |

### LinkedIn Tools

| Tool | Parameters | Description |
| :--- | :--- | :--- |
| `get_linkedin_profile` | — | Return authenticated user's name, person ID, and author URN. |
| `get_linkedin_member_urn` | — | Return the authenticated member's `urn:li:person:...` identifier. |
| `upload_linkedin_image` | `image_path` | Upload a local image (`JPG`, `JPEG`, `PNG`, `GIF`) and return its image URN. |
| `create_linkedin_post` | `text`, `image_urn?` | Publish a public LinkedIn post (text-only if `image_urn` is omitted). |
| `publish_linkedin_image_post` | `text`, `image_path?` | All-in-one helper: optionally upload an image and publish a text or image post. |

---

## Supported DSA Topics

`upload_solution` accepts topic keys case-insensitively and maps them to repository folders:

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
- A **LinkedIn OAuth 2.0 Access Token** with `openid`, `profile`, and `w_member_social` scopes

### Install Dependencies

Using **`uv`** (recommended):

```bash
uv sync
```

Or using **`pip`**:

```bash
pip install -r requirements.txt
```

### Configure `.env`

Create a `.env` file in the project root:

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
```

> **Note:** `GITHUB_REPO` must be the repository name only (not the full URL). `LINKEDIN_VERSION` uses the `YYYYMM` format (e.g., `202611`).

---

## Running the MCP Server

### Recommended

```bash
python main.py
```

Or with `uv`:

```bash
uv run main.py
```

### Direct / Module Execution

```bash
python src/server.py
```

```bash
python -m src.server
```

### MCP Client Configuration (Example)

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

> **Caution:** Both scripts in `tests/` are **live integration tests** — running them will actually upload a file to GitHub or publish a public post to LinkedIn.

```bash
# Read-only GitHub connectivity check
python src/github_tool.py

# Live upload test (creates/updates Hashing/test_contains_duplicate.py)
python tests/test_github.py

# Live LinkedIn post test (publishes assets/leetcode.png)
python tests/test_linkedin.py
```

---

## Security Notes

- Keep `.env` in `.gitignore` — **never** commit tokens or client secrets.
- Rotate your GitHub and LinkedIn tokens periodically and if they are ever exposed.
- Grant only the minimum required scopes/permissions to your API tokens.
- Avoid writing debug `print()` statements to `stdout` inside `src/server.py`, as `stdio` is reserved for MCP protocol messages.
