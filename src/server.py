
from mcp.server import MCPServer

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
# INITIALIZE INTEGRATIONS
# ----------------------------------------

github = GitHubTool()
linkedin = LinkedInTool()


# ========================================
# GITHUB MCP TOOLS
# ========================================

@mcp.tool()
def get_repo_info() -> dict:
    """Get information about the LeetCode GitHub repository."""
    return github.get_repo_info()


@mcp.tool()
def get_repo_structure() -> dict:
    """Get existing folders and files in the repository."""
    return github.get_repo_structure()


@mcp.tool()
def upload_solution(
    topic: str,
    filename: str,
    content: str,
    commit_message: str | None = None
) -> dict:
    """
    Upload a LeetCode solution into its corresponding DSA folder.

    Args:
        topic: DSA topic such as hashing, two_pointers, sorting.
        filename: Python solution filename.
        content: Complete Python solution code.
        commit_message: Optional Git commit message.
    """
    return github.upload_solution(
        topic=topic,
        filename=filename,
        content=content,
        commit_message=commit_message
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
    return linkedin.get_profile()


@mcp.tool()
def get_linkedin_member_urn() -> str:
    """
    Get the authenticated LinkedIn member URN.
    """
    return linkedin.get_member_urn()


@mcp.tool()
def upload_linkedin_image(image_path: str) -> dict:
    """
    Upload an image to LinkedIn.

    Args:
        image_path: Absolute path to the image.

    Returns:
        Image upload status and image URN.
    """
    return linkedin.upload_image(image_path)


@mcp.tool()
def create_linkedin_post(
    text: str,
    image_urn: str | None = None
) -> dict:
    """
    Publish a LinkedIn post (image is optional).

    Args:
        text: Post content.
        image_urn: Optional LinkedIn image URN from upload_linkedin_image.
    """
    return linkedin.create_post(
        text=text,
        image_urn=image_urn
    )


@mcp.tool()
def publish_linkedin_image_post(
    text: str,
    image_path: str | None = None
) -> dict:
    """
    Publish a LinkedIn post, optionally uploading an image first.

    Args:
        text: LinkedIn post content.
        image_path: Optional absolute path to the image. Omit for a text-only post.
    """
    return linkedin.publish_image_post(
        text=text,
        image_path=image_path
    )


# ========================================
# RUN MCP SERVER
# ========================================

if __name__ == "__main__":
    mcp.run(transport="stdio")
