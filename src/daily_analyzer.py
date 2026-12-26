from collections import defaultdict
from datetime import date, datetime
from typing import Any

from src.leetcode_client import DEFAULT_TIMEZONE, get_timezone

LEETCODE_TAG_TO_REPO_TOPIC = {
    "hash-table": "hashing",
    "linked-list": "linked_list",
    "queue": "queue",
    "recursion": "recursion",
    "binary-search": "searching",
    "sliding-window": "sliding_window",
    "two-pointers": "two_pointers",
    "matrix": "matrix",
    "sorting": "sorting",
    "stack": "stack",
    "monotonic-stack": "stack",
    "monotonic-queue": "queue",
}


def map_tags_to_topic(topic_tags: list[str] | None) -> str | None:
    if not topic_tags:
        return None
    for tag in topic_tags:
        slug = str(tag).strip().lower()
        if slug in LEETCODE_TAG_TO_REPO_TOPIC:
            return LEETCODE_TAG_TO_REPO_TOPIC[slug]
    return str(topic_tags[0]).strip().lower().replace("-", "_")


class DailyAnalyzer:
    """Groups and summarizes LeetCode submissions for a specific Asia/Kolkata date."""

    def __init__(self, timezone_name: str = DEFAULT_TIMEZONE) -> None:
        self.timezone_name = timezone_name
        self.tz = get_timezone(timezone_name)

    def analyze(
        self,
        raw_submissions: list[dict[str, Any]],
        target_date: date,
    ) -> dict[str, Any]:
        filtered: list[dict[str, Any]] = []
        for item in raw_submissions:
            ts = int(item["timestamp"])
            sub_date = datetime.fromtimestamp(ts, tz=self.tz).date()
            if sub_date == target_date:
                filtered.append(item)

        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in filtered:
            slug = str(item["titleSlug"]).strip().lower()
            grouped[slug].append(item)

        problems: list[dict[str, Any]] = []
        accepted_submissions = 0
        failed_submissions = 0
        unique_solved = 0

        for slug, attempts in grouped.items():
            attempts_sorted = sorted(attempts, key=lambda x: int(x["timestamp"]))
            accepted_attempts = [
                a for a in attempts_sorted if a.get("statusDisplay") == "Accepted"
            ]
            failed_attempts = [
                a for a in attempts_sorted if a.get("statusDisplay") != "Accepted"
            ]

            accepted_submissions += len(accepted_attempts)
            failed_submissions += len(failed_attempts)
            solved = len(accepted_attempts) > 0
            if solved:
                unique_solved += 1

            latest_accepted = accepted_attempts[-1] if accepted_attempts else None
            sample = latest_accepted or attempts_sorted[-1]

            problems.append(
                {
                    "title": sample.get("title"),
                    "title_slug": slug,
                    "solved": solved,
                    "total_attempts": len(attempts_sorted),
                    "accepted_count": len(accepted_attempts),
                    "failed_count": len(failed_attempts),
                    "statuses": [a.get("statusDisplay") for a in attempts_sorted],
                    "latest_accepted_submission_id": (
                        int(latest_accepted["id"]) if latest_accepted else None
                    ),
                    "language": sample.get("lang"),
                    "original_submission_date": target_date.isoformat(),
                }
            )

        return {
            "date": target_date.isoformat(),
            "timezone": self.timezone_name,
            "total_submissions": len(filtered),
            "accepted_submissions": accepted_submissions,
            "failed_submissions": failed_submissions,
            "unique_problems_attempted": len(problems),
            "unique_problems_solved": unique_solved,
            "problems": problems,
        }
