import logging
from datetime import date, datetime
from typing import Any

from src.daily_analyzer import DailyAnalyzer, map_tags_to_topic
from src.database.repository import DevJourneyRepository
from src.leetcode_auth import LeetCodeAuthError
from src.leetcode_client import DEFAULT_TIMEZONE, LeetCodeClientError, get_timezone
from src.leetcode_tool import LeetCodeTool

logger = logging.getLogger("devjourney-mcp")


class SubmissionService:
    """Fetches daily LeetCode activity, persists new submissions, and tracks pending items."""

    def __init__(
        self,
        leetcode_tool: LeetCodeTool,
        repository: DevJourneyRepository,
        analyzer: DailyAnalyzer | None = None,
        timezone_name: str = DEFAULT_TIMEZONE,
    ) -> None:
        self.leetcode = leetcode_tool
        self.repo = repository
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

    def _fetch_metadata_and_code(
        self,
        submission_id: int,
        title_slug: str,
        status: str,
        fetch_details: bool,
    ) -> dict[str, Any]:
        meta: dict[str, Any] = {
            "problem_id": title_slug,
            "difficulty": None,
            "topic": None,
            "source_code": None,
        }

        if fetch_details and self.leetcode.client.auth.is_authenticated:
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
                if status == "Accepted":
                    meta["source_code"] = details.get("code") or None
                return meta
            except (LeetCodeAuthError, LeetCodeClientError) as exc:
                logger.warning(
                    "Could not fetch submission details for %s: %s",
                    submission_id,
                    exc,
                )

        # Public fallback for problem_id / difficulty / topic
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

        submission_ids = [int(item["id"]) for item in raw_submissions]
        existing_ids = self.repo.get_existing_submission_ids(submission_ids)

        new_stored = 0
        already_stored = 0

        for item in raw_submissions:
            sid = int(item["id"])
            if sid in existing_ids:
                already_stored += 1
                continue

            ts = int(item["timestamp"])
            sub_date = datetime.fromtimestamp(ts, tz=self.tz).date()
            status = item.get("statusDisplay", "")
            slug = str(item.get("titleSlug", "")).strip().lower()

            meta = self._fetch_metadata_and_code(
                submission_id=sid,
                title_slug=slug,
                status=status,
                fetch_details=fetch_details,
            )

            _, created = self.repo.record_submission(
                submission_id=sid,
                problem_id=meta["problem_id"],
                title=item.get("title") or slug,
                title_slug=slug,
                programming_language=item.get("lang") or "unknown",
                submission_status=status,
                submission_timestamp=ts,
                original_submission_date=sub_date,
                difficulty=meta["difficulty"],
                source_code=meta["source_code"],
                topic=meta["topic"],
            )
            if created:
                new_stored += 1
            else:
                already_stored += 1

        pending = self.repo.get_pending_questions()

        return {
            **analysis,
            "persistence": {
                "new_submissions_stored": new_stored,
                "already_stored": already_stored,
            },
            "pending_count": len(pending),
            "pending_questions": pending,
        }
