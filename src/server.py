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
    from src.database.connection import create_db_engine, create_session_factory, init_db
    from src.database.repository import DevJourneyRepository
    from src.github_tool import GitHubTool
    from src.leetcode_tool import LeetCodeTool
    from src.linkedin_tool import LinkedInTool
    from src.services.publishing_service import PublishingService
    from src.services.submission_service import SubmissionService
except ImportError:
    from database.connection import create_db_engine, create_session_factory, init_db
    from database.repository import DevJourneyRepository
    from github_tool import GitHubTool
    from leetcode_tool import LeetCodeTool
    from linkedin_tool import LinkedInTool
    from services.publishing_service import PublishingService
    from services.submission_service import SubmissionService


# ----------------------------------------
# INITIALIZE MCP SERVER
# ----------------------------------------

mcp = MCPServer("DevJourney MCP")


# ----------------------------------------
# LAZY INTEGRATIONS
# ----------------------------------------

_github_client: GitHubTool | None = None
_linkedin_client: LinkedInTool | None = None
_leetcode_client: LeetCodeTool | None = None
_repository: DevJourneyRepository | None = None
_submission_service: SubmissionService | None = None
_publishing_service: PublishingService | None = None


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


def get_leetcode() -> LeetCodeTool:
    global _leetcode_client
    if _leetcode_client is None:
        _leetcode_client = LeetCodeTool()
    return _leetcode_client


def get_repository() -> DevJourneyRepository:
    global _repository
    if _repository is None:
        engine = create_db_engine()
        init_db(engine)
        _repository = DevJourneyRepository(create_session_factory(engine))
    return _repository


def get_submission_service() -> SubmissionService:
    global _submission_service
    if _submission_service is None:
        _submission_service = SubmissionService(
            leetcode_tool=get_leetcode(),
            repository=get_repository(),
        )
    return _submission_service


def get_publishing_service() -> PublishingService:
    global _publishing_service
    if _publishing_service is None:
        _publishing_service = PublishingService(
            repository=get_repository(),
            github_tool=get_github(),
            leetcode_tool=get_leetcode(),
            linkedin_tool=get_linkedin(),
        )
    return _publishing_service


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
# LEETCODE & ACTIVITY MCP TOOLS
# ========================================

@mcp.tool()
def get_leetcode_profile(username: str | None = None) -> dict:
    """
    Get public LeetCode profile and solved problem counts by difficulty.

    Args:
        username: Optional LeetCode username (defaults to configured LEETCODE_USERNAME).
    """
    try:
        return get_leetcode().get_profile(username=username)
    except Exception:
        logger.exception("get_leetcode_profile failed")
        raise


@mcp.tool()
def get_today_submissions(target_date: str | None = None) -> dict:
    """
    Fetch LeetCode submissions for today (or a specified YYYY-MM-DD date) in Asia/Kolkata.

    Args:
        target_date: Optional YYYY-MM-DD date string (defaults to today in Asia/Kolkata).
    """
    try:
        return get_leetcode().get_today_submissions(target_date=target_date)
    except Exception:
        logger.exception("get_today_submissions failed for target_date=%r", target_date)
        raise


@mcp.tool()
def get_submission_details(submission_id: int) -> dict:
    """
    Retrieve metadata and status details for a specific LeetCode submission.

    Args:
        submission_id: Numeric LeetCode submission ID.
    """
    try:
        return get_leetcode().get_submission_details(submission_id=submission_id)
    except Exception:
        logger.exception("get_submission_details failed for submission_id=%r", submission_id)
        raise


@mcp.tool()
def get_submission_code(submission_id: int) -> dict:
    """
    Retrieve submitted source code for a LeetCode submission when authenticated access permits.

    Args:
        submission_id: Numeric LeetCode submission ID.
    """
    try:
        return get_leetcode().get_submission_code(submission_id=submission_id)
    except Exception:
        logger.exception("get_submission_code failed for submission_id=%r", submission_id)
        raise


@mcp.tool()
def analyze_daily_activity(
    target_date: str | None = None,
    fetch_details: bool = True,
) -> dict:
    """
    Fetch LeetCode submissions for a date (Asia/Kolkata), group by problem, store new records in PostgreSQL, and list pending questions.

    Args:
        target_date: Optional YYYY-MM-DD date string (defaults to today in Asia/Kolkata).
        fetch_details: Whether to fetch problem metadata and accepted source code for new submissions.
    """
    try:
        return get_submission_service().analyze_daily_activity(
            target_date=target_date,
            fetch_details=fetch_details,
        )
    except Exception:
        logger.exception("analyze_daily_activity failed for target_date=%r", target_date)
        raise


@mcp.tool()
def get_pending_questions(platform: str | None = None) -> dict:
    """
    Get all accepted LeetCode questions still pending GitHub upload and/or LinkedIn publication, preserving original solve dates.

    Args:
        platform: Optional filter: 'github', 'linkedin', or omit for any pending platform.
    """
    try:
        return get_publishing_service().get_pending_questions(platform=platform)
    except Exception:
        logger.exception("get_pending_questions failed for platform=%r", platform)
        raise


@mcp.tool()
def mark_questions_published(
    submission_ids: list[int],
    platform: str,
    linkedin_post_id: str | None = None,
) -> dict:
    """
    Mark accepted submissions as published on GitHub and/or LinkedIn in PostgreSQL.

    Args:
        submission_ids: List of numeric LeetCode submission IDs to mark.
        platform: Target platform: 'github', 'linkedin', or 'both'.
        linkedin_post_id: Optional LinkedIn post URN when marking LinkedIn as published.
    """
    try:
        return get_publishing_service().mark_questions_published(
            submission_ids=submission_ids,
            platform=platform,
            linkedin_post_id=linkedin_post_id,
        )
    except Exception:
        logger.exception("mark_questions_published failed for platform=%r", platform)
        raise


@mcp.tool()
def get_coding_history(limit: int = 50, offset: int = 0) -> dict:
    """
    Retrieve persisted LeetCode submission and publishing history from PostgreSQL.

    Args:
        limit: Maximum number of records to return (1-200, default 50).
        offset: Pagination offset (default 0).
    """
    try:
        return get_publishing_service().get_coding_history(limit=limit, offset=offset)
    except Exception:
        logger.exception("get_coding_history failed")
        raise


@mcp.tool()
def upload_pending_solutions_to_github(
    submission_ids: list[int] | None = None,
) -> dict:
    """
    Upload pending accepted LeetCode solutions to GitHub, preventing duplicates and updating PostgreSQL status.

    Args:
        submission_ids: Optional list of specific submission IDs (defaults to all GitHub-pending accepted questions).
    """
    try:
        return get_publishing_service().upload_pending_to_github(
            submission_ids=submission_ids
        )
    except Exception:
        logger.exception("upload_pending_solutions_to_github failed")
        raise


@mcp.tool()
def prepare_daily_linkedin_post(
    day_number: int,
    techniques: dict[str, str] | None = None,
    submission_ids: list[int] | None = None,
) -> dict:
    """
    Generate a combined LinkedIn progress post draft from all pending unpublished questions, preserving original solve dates. Does NOT publish.

    Args:
        day_number: Challenge day number (e.g. 87).
        techniques: Optional mapping of problem ID or title_slug to a short technique summary.
        submission_ids: Optional subset of pending submission IDs to include.
    """
    try:
        return get_publishing_service().prepare_daily_linkedin_post(
            day_number=day_number,
            techniques=techniques,
            submission_ids=submission_ids,
        )
    except Exception:
        logger.exception("prepare_daily_linkedin_post failed")
        raise


@mcp.tool()
def publish_daily_linkedin_post(
    text: str,
    submission_ids: list[int],
    approved: bool = False,
    image_path: str | None = None,
) -> dict:
    """
    Publish an approved daily LinkedIn post and mark the included submissions as published in PostgreSQL.

    Args:
        text: Approved LinkedIn post text.
        submission_ids: List of submission IDs covered by the post.
        approved: Must be explicitly set to True after user confirmation.
        image_path: Optional image path to attach to the post.
    """
    try:
        return get_publishing_service().publish_daily_linkedin_post(
            text=text,
            submission_ids=submission_ids,
            approved=approved,
            image_path=image_path,
        )
    except Exception:
        logger.exception("publish_daily_linkedin_post failed")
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
