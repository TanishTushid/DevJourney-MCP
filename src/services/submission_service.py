import logging
from datetime import date, datetime
from typing import Any

from src.daily_analyzer import DailyAnalyzer, map_tags_to_topic
from src.github_tool import GitHubTool
from src.leetcode_auth import LeetCodeAuthError
from src.leetcode_client import DEFAULT_TIMEZONE, LeetCodeClientError, get_timezone
from src.leetcode_tool import LeetCodeTool

logger = logging.getLogger("devjourney-mcp")


class SubmissionService:
    """Fetches daily LeetCode activity and enriches it with problem metadata and GitHub status."""

    def __init__(
        self,
        leetcode_tool: LeetCodeTool,
        github_tool: GitHubTool | None = None,
        analyzer: DailyAnalyzer | None = None,
        timezone_name: str = DEFAULT_TIMEZONE,
    ) -> None:
        self.leetcode = leetcode_tool
        self.github = github_tool
        self.timezone_name = timezone_name
        self.tz = get_timezone(timezone_name)
        self.analyzer = analyzer or DailyAnalyzer(timezone_name=timezone_name)

    def _parse_date(self, target_date: str | date | None) -> date:
        if target_date is None:
            return datetime.now(self.tz).date()
        if isinstance(target_date, date) and not isinstance(target_date, datetime):
            return target_date
        if isinstance(target_date, str) and target_date.strip():
            return date.fromisoformat(target_date.strip())
        raise ValueError("target_date must be a YYYY-MM-DD string or date object")

    def _fetch_question_metadata(
        self,
        submission_id: int | None,
        title_slug: str,
        fetch_details: bool,
    ) -> dict[str, Any]:
        meta: dict[str, Any] = {
            "problem_id": title_slug,
            "difficulty": None,
            "topic": None,
        }

        if fetch_details and submission_id and self.leetcode.client.auth.is_authenticated:
            try:
                details = self.leetcode.client.get_submission_details(submission_id)
                question = details.get("question") or {}
                tags = [t.get("slug") for t in (question.get("topicTags") or []) if t.get("slug")]
                meta["problem_id"] = str(
                    question.get("questionFrontendId")
                    or question.get("questionId")
                    or title_slug
                )
                meta["difficulty"] = question.get("difficulty")
                meta["topic"] = map_tags_to_topic(tags)
                return meta
            except (LeetCodeAuthError, LeetCodeClientError) as exc:
                logger.warning("Could not fetch submission details for %s: %s", submission_id, exc)

        try:
            q = self.leetcode.client.get_question_data(title_slug)
            tags = [t.get("slug") for t in (q.get("topicTags") or []) if t.get("slug")]
            meta["problem_id"] = str(
                q.get("questionFrontendId") or q.get("questionId") or title_slug
            )
            meta["difficulty"] = q.get("difficulty")
            meta["topic"] = map_tags_to_topic(tags)
        except LeetCodeClientError as exc:
            logger.warning("Could not fetch questionData for %s: %s", title_slug, exc)

        return meta

    def _check_github_uploaded(
        self,
        topic: str | None,
        problem_id: str,
        title_slug: str,
    ) -> tuple[bool, list[str]]:
        if self.github is None or not topic or topic.lower() not in self.github.topic_folders:
            return False, []

        slug_under = title_slug.replace("-", "_")
        for candidate in (slug_under, f"{problem_id}_{slug_under}"):
            res = self.github.solution_exists(topic=topic, problem_slug=candidate)
            if res.get("exists"):
                return True, res.get("matches", [])
        return False, []

    def analyze_daily_activity(
        self,
        target_date: str | date | None = None,
        fetch_details: bool = True,
    ) -> dict[str, Any]:
        day = self._parse_date(target_date)
        raw_submissions = self.leetcode.client.get_submissions_for_date(
            target_date=day,
            timezone_name=self.timezone_name,
        )

        analysis = self.analyzer.analyze(raw_submissions, target_date=day)

        pending_github: list[dict[str, Any]] = []
        for problem in analysis["problems"]:
            meta = self._fetch_question_metadata(
                submission_id=problem.get("latest_accepted_submission_id"),
                title_slug=problem["title_slug"],
                fetch_details=fetch_details,
            )
            problem["problem_id"] = meta["problem_id"]
            problem["difficulty"] = meta["difficulty"]
            problem["topic"] = meta["topic"]

            uploaded, matches = self._check_github_uploaded(
                topic=meta["topic"],
                problem_id=meta["problem_id"],
                title_slug=problem["title_slug"],
            )
            problem["github_uploaded"] = uploaded
            problem["github_matches"] = matches

            if problem["solved"] and not uploaded:
                pending_github.append(problem)

        return {
            **analysis,
            "pending_github_count": len(pending_github),
            "pending_github_questions": pending_github,
        }
