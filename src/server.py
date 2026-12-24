import logging
import os
import sys
import traceback
from functools import lru_cache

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

@lru_cache(maxsize=1)
def get_github() -> GitHubTool:
    return GitHubTool()


@lru_cache(maxsize=1)
def get_linkedin() -> LinkedInTool:
    return LinkedInTool()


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

    Args:
        topic: DSA topic folder or slug (e.g. 'Sliding_window', 'sliding-window', 'hashing').
        problem_slug: Problem name or slug (e.g. 'longest_substring', 'longest-substring.py').

    Returns:
        Dict with exists, topic, problem_slug, matches, and branch.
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
    """
    Upload a LeetCode solution into its corresponding DSA folder.

    Args:
        topic: DSA topic such as hashing, two_pointers, sorting.
        filename: Python solution filename.
        content: Complete Python solution code.
        commit_message: Optional Git commit message.
    """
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
    """
    Get authenticated LinkedIn profile information.

    Returns:
        Name, person ID and author URN.
    """
    return get_linkedin().get_profile()


@mcp.tool()
def get_linkedin_member_urn() -> str:
    """
    Get the authenticated LinkedIn member URN.
    """
    return get_linkedin().get_member_urn()


@mcp.tool()
def upload_linkedin_image(image_path: str) -> dict:
    """
    Upload an image to LinkedIn.

    Args:
        image_path: Absolute path to the image.

    Returns:
        Image upload status and image URN.
    """
    return get_linkedin().upload_image(image_path)


@mcp.tool()
def create_linkedin_post(
    text: str,
    image_urn: str | None = None,
) -> dict:
    """
    Publish a LinkedIn post (image is optional).

    Args:
        text: Post content.
        image_urn: Optional LinkedIn image URN from upload_linkedin_image.
    """
    return get_linkedin().create_post(
        text=text,
        image_urn=image_urn,
    )


@mcp.tool()
def publish_linkedin_image_post(
    text: str,
    image_path: str | None = None,
) -> dict:
    """
    Publish a LinkedIn post, optionally uploading an image first.

    Args:
        text: LinkedIn post content.
        image_path: Optional absolute path to the image. Omit for a text-only post.
    """
    return get_linkedin().publish_image_post(
        text=text,
        image_path=image_path,
    )


@mcp.tool()
def edit_linkedin_post(
    post_urn: str,
    new_text: str,
) -> dict:
    """
    Edit the commentary text of an existing LinkedIn post via PARTIAL_UPDATE.

    Args:
        post_urn: LinkedIn post URN (e.g. 'urn:li:share:...' or 'urn:li:ugcPost:...').
        new_text: Updated post commentary text.
    """
    try:
        return get_linkedin().edit_post(post_urn=post_urn, new_text=new_text)
    except Exception:
        logger.exception("edit_linkedin_post failed for post_urn=%r", post_urn)
        raise


@mcp.tool()
def delete_linkedin_post(post_urn: str) -> dict:
    """
    Delete an existing LinkedIn post by its post URN.

    Args:
        post_urn: LinkedIn post URN (e.g. 'urn:li:share:...' or 'urn:li:ugcPost:...').
    """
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

    print(
        f"Starting DevJourney MCP transport={transport} host={host} port={port} path={path}",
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
            mcp.run(transport="stdio")
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.stderr.flush()
        raise
