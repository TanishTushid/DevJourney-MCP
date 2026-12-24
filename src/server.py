
import logging
import os
import sys
import traceback
from functools import lru_cache

from dotenv import load_dotenv
from mcp.server import MCPServer

load_dotenv()

# ========================================
# LOGGING CONFIGURATION
# ========================================

logger = logging.getLogger("devjourney-mcp")

if not logger.handlers:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        )
    )
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


# ========================================
# IMPORT TOOLS
# ========================================

try:
    from src.github_tool import GitHubTool
    from src.linkedin_tool import LinkedInTool
except ImportError:
    from github_tool import GitHubTool
    from linkedin_tool import LinkedInTool


# ========================================
# INITIALIZE MCP SERVER
# ========================================

mcp = MCPServer("DevJourney MCP")


# ========================================
# LAZY INTEGRATIONS
# ========================================

@lru_cache(maxsize=1)
def get_github() -> GitHubTool:
    return GitHubTool()


@lru_cache(maxsize=1)
def get_linkedin() -> LinkedInTool:
    return LinkedInTool()


# ========================================
# COMMON LINKEDIN TEXT LOGGER
# ========================================

def log_linkedin_text(action: str, text: str):

    if not isinstance(text, str):
        logger.error(
            "LinkedIn %s: text is not a string. Type=%s",
            action,
            type(text).__name__,
        )
        raise TypeError("LinkedIn post text must be a string")

    logger.info(
        "LinkedIn %s INPUT | Characters=%d | Lines=%d | Preview=%r",
        action,
        len(text),
        len(text.splitlines()),
        text[:200],
    )

    if not text.strip():
        raise ValueError("LinkedIn post text cannot be empty")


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
def check_solution_exists(
    topic: str,
    problem_slug: str,
) -> dict:
    """Check whether a LeetCode solution exists on GitHub."""

    try:
        return get_github().solution_exists(
            topic=topic,
            problem_slug=problem_slug,
        )
    except Exception:
        logger.exception("check_solution_exists failed")
        raise


@mcp.tool()
def upload_solution(
    topic: str,
    filename: str,
    content: str,
    commit_message: str | None = None,
) -> dict:
    """Upload a LeetCode solution to GitHub."""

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
    """Get authenticated LinkedIn member URN."""

    return get_linkedin().get_member_urn()


@mcp.tool()
def upload_linkedin_image(
    image_path: str,
) -> dict:
    """Upload an image to LinkedIn."""

    return get_linkedin().upload_image(image_path)


# ========================================
# CREATE LINKEDIN POST
# ========================================

@mcp.tool()
def create_linkedin_post(
    text: str,
    image_urn: str | None = None,
) -> dict:
    """
    Publish a LinkedIn post.

    Supports multiline text and optional images.
    """

    try:
        log_linkedin_text("CREATE", text)

        result = get_linkedin().create_post(
            text=text,
            image_urn=image_urn,
        )

        logger.info(
            "LinkedIn CREATE RESULT | %s",
            result,
        )

        return result

    except Exception:
        logger.exception("create_linkedin_post failed")
        raise


# ========================================
# PUBLISH LINKEDIN IMAGE POST
# ========================================

@mcp.tool()
def publish_linkedin_image_post(
    text: str,
    image_path: str | None = None,
) -> dict:
    """Publish a LinkedIn post with an optional image."""

    try:
        log_linkedin_text("IMAGE POST", text)

        result = get_linkedin().publish_image_post(
            text=text,
            image_path=image_path,
        )

        logger.info(
            "LinkedIn IMAGE POST RESULT | %s",
            result,
        )

        return result

    except Exception:
        logger.exception("publish_linkedin_image_post failed")
        raise


# ========================================
# EDIT LINKEDIN POST
# ========================================

@mcp.tool()
def edit_linkedin_post(
    post_urn: str,
    new_text: str,
) -> dict:
    """
    Edit the commentary text of an existing LinkedIn post.
    """

    try:
        log_linkedin_text("EDIT", new_text)

        result = get_linkedin().edit_post(
            post_urn=post_urn,
            new_text=new_text,
        )

        logger.info(
            "LinkedIn EDIT RESULT | %s",
            result,
        )

        return result

    except Exception:
        logger.exception(
            "edit_linkedin_post failed for post_urn=%r",
            post_urn,
        )
        raise


# ========================================
# DELETE LINKEDIN POST
# ========================================

@mcp.tool()
def delete_linkedin_post(
    post_urn: str,
) -> dict:
    """Delete an existing LinkedIn post."""

    try:
        result = get_linkedin().delete_post(
            post_urn=post_urn,
        )

        logger.info(
            "LinkedIn DELETE RESULT | %s",
            result,
        )

        return result

    except Exception:
        logger.exception(
            "delete_linkedin_post failed for post_urn=%r",
            post_urn,
        )
        raise


# ========================================
# RUN MCP SERVER
# ========================================

if __name__ == "__main__":

    transport = os.getenv(
        "MCP_TRANSPORT",
        "streamable-http",
    ).strip().lower()

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    path = os.getenv("MCP_HTTP_PATH", "/mcp")

    print(
        f"Starting DevJourney MCP "
        f"transport={transport} "
        f"host={host} "
        f"port={port} "
        f"path={path}",
        file=sys.stderr,
        flush=True,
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

            mcp.run(
                transport="stdio",
            )

    except Exception:

        traceback.print_exc(file=sys.stderr)
        sys.stderr.flush()
        raise
