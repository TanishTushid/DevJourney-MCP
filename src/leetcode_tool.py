from datetime import date, datetime
from typing import Any

from src.leetcode_auth import LeetCodeAuth
from src.leetcode_client import DEFAULT_TIMEZONE, LeetCodeClient, get_timezone

STATUS_CODE_MAP = {
    10: "Accepted",
    11: "Wrong Answer",
    12: "Memory Limit Exceeded",
    13: "Output Limit Exceeded",
    14: "Time Limit Exceeded",
    15: "Runtime Error",
    16: "Internal Error",
    20: "Compile Error",
}


class LeetCodeTool:
    """High-level read-only LeetCode activity facade."""

    def __init__(
        self,
        client: LeetCodeClient | None = None,
        timezone_name: str = DEFAULT_TIMEZONE,
    ) -> None:
        self.client = client or LeetCodeClient(auth=LeetCodeAuth())
        self.timezone_name = timezone_name
        self.tz = get_timezone(timezone_name)

    def _parse_date(self, target_date: str | date | None) -> date:
        if target_date is None:
            return datetime.now(self.tz).date()
        if isinstance(target_date, date) and not isinstance(target_date, datetime):
            return target_date
        if isinstance(target_date, str) and target_date.strip():
            return date.fromisoformat(target_date.strip())
        raise ValueError("target_date must be a YYYY-MM-DD string or date object")

    def get_profile(self, username: str | None = None) -> dict[str, Any]:
        raw = self.client.get_user_profile(username=username)
        profile = raw.get("profile") or {}
        stats_list = (raw.get("submitStats") or {}).get("acSubmissionNum") or []
        solved_by_difficulty = {
            item["difficulty"]: item["count"]
            for item in stats_list
            if "difficulty" in item and "count" in item
        }
        return {
            "username": raw.get("username"),
            "real_name": profile.get("realName"),
            "ranking": profile.get("ranking"),
            "solved_counts": solved_by_difficulty,
            "authenticated_session": self.client.auth.is_authenticated,
        }

    def get_today_submissions(
        self,
        target_date: str | date | None = None,
    ) -> dict[str, Any]:
        day = self._parse_date(target_date)
        raw_items = self.client.get_submissions_for_date(
            target_date=day,
            timezone_name=self.timezone_name,
        )

        submissions: list[dict[str, Any]] = []
        accepted_count = 0

        for item in raw_items:
            ts = int(item["timestamp"])
            dt_ist = datetime.fromtimestamp(ts, tz=self.tz)
            status = item.get("statusDisplay", "")
            if status == "Accepted":
                accepted_count += 1

            submissions.append(
                {
                    "submission_id": int(item["id"]),
                    "title": item.get("title"),
                    "title_slug": item.get("titleSlug"),
                    "status": status,
                    "language": item.get("lang"),
                    "timestamp": ts,
                    "submission_date": dt_ist.date().isoformat(),
                    "submission_time": dt_ist.isoformat(),
                    "runtime": item.get("runtime"),
                    "memory": item.get("memory"),
                }
            )

        return {
            "date": day.isoformat(),
            "timezone": self.timezone_name,
            "total_submissions": len(submissions),
            "accepted_submissions": accepted_count,
            "submissions": submissions,
        }

    def get_submission_details(self, submission_id: int) -> dict[str, Any]:
        details = self.client.get_submission_details(submission_id)
        question = details.get("question") or {}
        lang_info = details.get("lang") or {}
        ts = int(details["timestamp"])
        dt_ist = datetime.fromtimestamp(ts, tz=self.tz)
        status_code = details.get("statusCode")

        return {
            "submission_id": submission_id,
            "problem_id": question.get("questionFrontendId") or question.get("questionId"),
            "title": question.get("title"),
            "title_slug": question.get("titleSlug"),
            "difficulty": question.get("difficulty"),
            "topic_tags": [t["slug"] for t in (question.get("topicTags") or [])],
            "programming_language": lang_info.get("name"),
            "submission_status": STATUS_CODE_MAP.get(status_code, f"Status({status_code})"),
            "runtime": details.get("runtimeDisplay") or details.get("runtime"),
            "memory": details.get("memoryDisplay") or details.get("memory"),
            "timestamp": ts,
            "original_submission_date": dt_ist.date().isoformat(),
            "has_code": bool(details.get("code")),
        }

    def get_submission_code(self, submission_id: int) -> dict[str, Any]:
        details = self.client.get_submission_details(submission_id)
        question = details.get("question") or {}
        lang_info = details.get("lang") or {}
        code = details.get("code")

        return {
            "submission_id": submission_id,
            "problem_id": question.get("questionFrontendId") or question.get("questionId"),
            "title": question.get("title"),
            "title_slug": question.get("titleSlug"),
            "programming_language": lang_info.get("name"),
            "code_available": bool(code),
            "code": code if code else None,
            "message": (
                "Source code retrieved successfully"
                if code
                else "Source code is not available for this submission"
            ),
        }
