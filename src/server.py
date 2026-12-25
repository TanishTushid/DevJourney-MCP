import logging
import os
import sys
import traceback

from dotenv import load_dotenv
from mcp.server import MCPServer

load_dotenv()

logger = logging.getLogger("devjourney-mcp")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

try:
    from src.github_tool import GitHubTool
    from src.linkedin_tool import LinkedInTool
except ImportError:
    from github_tool import GitHubTool
    from linkedin_tool import LinkedInTool


# ----------------------------------------
# INITIALIZE MCP SERVER
# ----------------------------------------

mcp = MCPServer("DevJourney MCP")


# ----------------------------------------
# LAZY INTEGRATIONS
# ----------------------------------------

_github_client: GitHubTool | None = None
_linkedin_client: LinkedInTool | None = None


def get_github() -> GitHubTool:
    global _github_client
    if _github_client is None:
        _github_client = GitHubTool()
    return _github_client


def get_linkedin() -> LinkedInTool:
    global _linkedin_client
    if _linkedin_client is None:
        _linkedin_client = LinkedInTool()
    return _linkedin_client


# ========================================
# GITHUB MCP TOOLS
# ========================================

@mcp.tool()
def get_repo_info() -> dict:
    """Get information about the LeetCode GitHub repository."""
    return get_github().get_repo_info()


@mcp.tool()
def get_repo_structure() -> dict:
    """Get existing folders and files in the repository."""
    return get_github().get_repo_structure()


@mcp.tool()
def check_solution_exists(topic: str, problem_slug: str) -> dict:
    """
    Check whether a LeetCode solution already exists in a topic folder on GitHub (read-only).
    """
    try:
        return get_github().solution_exists(topic=topic, problem_slug=problem_slug)
    except Exception:
        logger.exception(
            "check_solution_exists failed for topic=%r problem_slug=%r",
            topic,
            problem_slug,
        )
        raise


@mcp.tool()
def upload_solution(
    topic: str,
    filename: str,
    content: str,
    commit_message: str | None = None,
) -> dict:
    """Upload a LeetCode solution into its corresponding DSA folder."""
    return get_github().upload_solution(
        topic=topic,
        filename=filename,
        content=content,
        commit_message=commit_message,
    )


# ========================================
# LINKEDIN MCP TOOLS
# ========================================

@mcp.tool()
def get_linkedin_profile() -> dict:
    """Get authenticated LinkedIn profile information."""
    return get_linkedin().get_profile()


@mcp.tool()
def get_linkedin_member_urn() -> str:
    """Get the authenticated LinkedIn member URN."""
    return get_linkedin().get_member_urn()


@mcp.tool()
def upload_linkedin_image(image_path: str) -> dict:
    """Upload an image to LinkedIn."""
    cleaned_path = image_path.strip()
    if not cleaned_path:
        raise ValueError("image_path cannot be empty")
    return get_linkedin().upload_image(cleaned_path)


@mcp.tool()
def create_linkedin_post(
    text: str,
    image_urn: str | None = None,
) -> dict:
    """Publish a LinkedIn post (image is optional)."""
    cleaned_urn = image_urn.strip() if isinstance(image_urn, str) and image_urn.strip() else None
    logger.info("create_linkedin_post text_len=%d has_image_urn=%s", len(text), bool(cleaned_urn))
    try:
        return get_linkedin().create_post(text=text, image_urn=cleaned_urn)
    except Exception:
        logger.exception("create_linkedin_post failed")
        raise


@mcp.tool()
def publish_linkedin_image_post(
    text: str,
    image_path: str | None = None,
) -> dict:
    """Publish a LinkedIn post, optionally uploading an image first."""
    cleaned_path = image_path.strip() if isinstance(image_path, str) and image_path.strip() else None
    logger.info("publish_linkedin_image_post text_len=%d has_image_path=%s", len(text), bool(cleaned_path))
    try:
        return get_linkedin().publish_image_post(text=text, image_path=cleaned_path)
    except Exception:
        logger.exception("publish_linkedin_image_post failed")
        raise


@mcp.tool()
def edit_linkedin_post(
    post_urn: str,
    new_text: str,
) -> dict:
    """Edit the commentary text of an existing LinkedIn post via PARTIAL_UPDATE."""
    try:
        return get_linkedin().edit_post(post_urn=post_urn, new_text=new_text)
    except Exception:
        logger.exception("edit_linkedin_post failed for post_urn=%r", post_urn)
        raise


@mcp.tool()
def delete_linkedin_post(post_urn: str) -> dict:
    """Delete an existing LinkedIn post by its post URN."""
    try:
        return get_linkedin().delete_post(post_urn=post_urn)
    except Exception:
        logger.exception("delete_linkedin_post failed for post_urn=%r", post_urn)
        raise


# ========================================
# RUN MCP SERVER
# ========================================

if __name__ == "__main__":
    transport = os.getenv("MCP_TRANSPORT", "streamable-http").strip().lower()
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    path = os.getenv("MCP_HTTP_PATH", "/mcp")

    logger.info(
        "Starting DevJourney MCP transport=%s host=%s port=%s path=%s",
        transport,
        host,
        port,
        path,
    )

    try:
        if transport == "streamable-http":
            mcp.run(
                transport="streamable-http",
                host=host,
                port=port,
                streamable_http_path=path,
            )
        else:
            mcp.run(transport="stdio")
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.stderr.flush()
        raise
