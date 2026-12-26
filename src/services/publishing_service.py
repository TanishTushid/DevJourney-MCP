from collections import defaultdict
from datetime import datetime, timedelta
import logging
import re
from typing import Any

from src.daily_analyzer import map_tags_to_topic
from src.github_tool import GitHubTool
from src.leetcode_auth import LeetCodeAuthError
from src.leetcode_client import DEFAULT_TIMEZONE, LeetCodeClientError, get_timezone
from src.leetcode_tool import LeetCodeTool
from src.linkedin_tool import LinkedInTool

logger = logging.getLogger("devjourney-mcp")


class PublishingService:
    """Stateless orchestration for pending GitHub uploads, LeetCode history, and LinkedIn posts."""

    def __init__(
        self,
        leetcode_tool: LeetCodeTool,
        github_tool: GitHubTool | None = None,
        linkedin_tool: LinkedInTool | None = None,
        timezone_name: str = DEFAULT_TIMEZONE,
    ) -> None:
        self.leetcode = leetcode_tool
        self.github = github_tool
        self.linkedin = linkedin_tool
        self.timezone_name = timezone_name
        self.tz = get_timezone(timezone_name)

    def _fetch_recent_accepted(self, days: int = 7, max_pages: int = 10) -> list[dict[str, Any]]:
        if isinstance(days, bool) or not isinstance(days, int) or not (1 <= days <= 30):
            raise ValueError("days must be an integer between 1 and 30")

        cutoff_date = datetime.now(self.tz).date() - timedelta(days=days - 1)
        raw_items: list[dict[str, Any]] = []

        if self.leetcode.client.auth.is_authenticated:
            offset = 0
            page_size = 20
            for _ in range(max_pages):
                page = self.leetcode.client.get_submissions_page(offset=offset, limit=page_size)
                items = page["submissions"]
                if not items:
                    break
                reached_older = False
                for item in items:
                    ts = int(item["timestamp"])
                    sub_date = datetime.fromtimestamp(ts, tz=self.tz).date()
                    if sub_date >= cutoff_date:
                        raw_items.append(item)
                    else:
                        reached_older = True
                if reached_older or not page["has_next"]:
                    break
                offset += page_size
        else:
            for item in self.leetcode.client.get_recent_submissions(limit=20):
                ts = int(item["timestamp"])
                if datetime.fromtimestamp(ts, tz=self.tz).date() >= cutoff_date:
                    raw_items.append(item)

        # Deduplicate accepted problems, preserving earliest solve date and latest accepted submission ID
        by_slug: dict[str, dict[str, Any]] = {}
        for item in sorted(raw_items, key=lambda x: int(x["timestamp"])):
            if item.get("statusDisplay") != "Accepted":
                continue
            slug = str(item.get("titleSlug", "")).strip().lower()
            ts = int(item["timestamp"])
            sub_date = datetime.fromtimestamp(ts, tz=self.tz).date().isoformat()
            sid = int(item["id"])

            if slug not in by_slug:
                by_slug[slug] = {
                    "submission_id": sid,
                    "title": item.get("title") or slug,
                    "title_slug": slug,
                    "programming_language": item.get("lang") or "unknown",
                    "original_submission_date": sub_date,
                    "timestamp": ts,
                }
            else:
                by_slug[slug]["submission_id"] = sid
                by_slug[slug]["programming_language"] = item.get("lang") or by_slug[slug]["programming_language"]
                by_slug[slug]["timestamp"] = ts

        return sorted(
            by_slug.values(),
            key=lambda x: (x["original_submission_date"], x["timestamp"]),
        )

    def _enrich_with_question_data(self, item: dict[str, Any]) -> dict[str, Any]:
        slug = item["title_slug"]
        enriched = dict(item)
        enriched.setdefault("problem_id", slug)
        enriched.setdefault("difficulty", None)
        enriched.setdefault("topic", None)

        try:
            q = self.leetcode.client.get_question_data(slug)
            tags = [t.get("slug") for t in (q.get("topicTags") or []) if t.get("slug")]
            enriched["problem_id"] = str(
                q.get("questionFrontendId") or q.get("questionId") or slug
            )
            enriched["difficulty"] = q.get("difficulty")
            enriched["topic"] = map_tags_to_topic(tags)
        except LeetCodeClientError as exc:
            logger.warning("Could not fetch questionData for %s: %s", slug, exc)

        return enriched

    def _find_on_github(self, topic: str | None, problem_id: str, title_slug: str) -> str | None:
        if self.github is None or not topic or topic.lower() not in self.github.topic_folders:
            return None
        slug_under = title_slug.replace("-", "_")
        for candidate in (slug_under, f"{problem_id}_{slug_under}"):
            res = self.github.solution_exists(topic=topic, problem_slug=candidate)
            if res.get("exists"):
                return res["matches"][0]
        return None

    def get_pending_questions(self, days: int = 7) -> dict[str, Any]:
        accepted = self._fetch_recent_accepted(days=days)
        pending: list[dict[str, Any]] = []
        already_uploaded: list[dict[str, Any]] = []

        for item in accepted:
            enriched = self._enrich_with_question_data(item)
            existing_path = self._find_on_github(
                topic=enriched.get("topic"),
                problem_id=enriched["problem_id"],
                title_slug=enriched["title_slug"],
            )
            if existing_path:
                enriched["github_status"] = "uploaded"
                enriched["github_file_path"] = existing_path
                already_uploaded.append(enriched)
            else:
                enriched["github_status"] = "pending"
                enriched["github_file_path"] = None
                pending.append(enriched)

        by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for q in pending:
            by_date[q["original_submission_date"]].append(q)

        return {
            "days_checked": days,
            "timezone": self.timezone_name,
            "total_pending": len(pending),
            "already_on_github_count": len(already_uploaded),
            "dates_represented": sorted(by_date.keys()),
            "by_date": dict(by_date),
            "questions": pending,
        }

    def get_coding_history(self, limit: int = 20, offset: int = 0) -> dict[str, Any]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 50):
            raise ValueError("limit must be an integer between 1 and 50")
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError("offset must be a non-negative integer")

        if self.leetcode.client.auth.is_authenticated:
            page = self.leetcode.client.get_submissions_page(offset=offset, limit=limit)
            raw_items = page["submissions"]
            has_next = page["has_next"]
        else:
            raw_items = self.leetcode.client.get_recent_submissions(limit=limit)
            has_next = False

        items: list[dict[str, Any]] = []
        for item in raw_items:
            ts = int(item["timestamp"])
            dt_ist = datetime.fromtimestamp(ts, tz=self.tz)
            items.append(
                {
                    "submission_id": int(item["id"]),
                    "title": item.get("title"),
                    "title_slug": item.get("titleSlug"),
                    "status": item.get("statusDisplay"),
                    "language": item.get("lang"),
                    "timestamp": ts,
                    "submission_date": dt_ist.date().isoformat(),
                    "submission_time": dt_ist.isoformat(),
                    "runtime": item.get("runtime"),
                    "memory": item.get("memory"),
                }
            )

        return {
            "timezone": self.timezone_name,
            "limit": limit,
            "offset": offset,
            "has_next": has_next,
            "count": len(items),
            "items": items,
        }

    @staticmethod
    def _build_solution_filename(problem_id: str, title_slug: str) -> str:
        safe_slug = re.sub(
            r"[^a-z0-9_]+", "_", title_slug.strip().lower().replace("-", "_")
        ).strip("_")
        safe_pid = re.sub(r"[^a-zA-Z0-9]+", "", str(problem_id))
        if safe_pid and not safe_slug.startswith(f"{safe_pid}_"):
            return f"{safe_pid}_{safe_slug}.py"
        return f"{safe_slug}.py"

    def upload_pending_to_github(
        self,
        submission_ids: list[int] | None = None,
        days: int = 7,
    ) -> dict[str, Any]:
        if self.github is None:
            raise RuntimeError("GitHubTool is not configured on PublishingService")

        candidates: list[dict[str, Any]] = []
        if submission_ids is not None:
            if not isinstance(submission_ids, list) or not submission_ids:
                raise ValueError("submission_ids must be a non-empty list of integers when provided")
            for sid in submission_ids:
                if isinstance(sid, bool) or not isinstance(sid, int) or sid <= 0:
                    raise ValueError(f"Invalid submission_id: {sid!r}")
                details = self.leetcode.get_submission_details(sid)
                candidates.append(
                    {
                        "submission_id": sid,
                        "problem_id": str(details.get("problem_id") or details.get("title_slug")),
                        "title": details.get("title"),
                        "title_slug": details.get("title_slug"),
                        "programming_language": details.get("programming_language"),
                        "submission_status": details.get("submission_status"),
                        "topic": map_tags_to_topic(details.get("topic_tags")),
                    }
                )
        else:
            pending = self.get_pending_questions(days=days)
            for item in pending["questions"]:
                candidates.append({**item, "submission_status": "Accepted"})

        results: list[dict[str, Any]] = []
        uploaded_count = 0
        skipped_count = 0
        failed_count = 0

        for item in candidates:
            sid = item["submission_id"]
            if item.get("submission_status") != "Accepted":
                skipped_count += 1
                results.append({
                    "submission_id": sid,
                    "problem_id": item.get("problem_id"),
                    "status": "skipped_not_accepted",
                })
                continue

            topic = item.get("topic")
            if not topic or topic.lower() not in self.github.topic_folders:
                skipped_count += 1
                results.append({
                    "submission_id": sid,
                    "problem_id": item.get("problem_id"),
                    "title": item.get("title"),
                    "status": "skipped_unsupported_topic",
                    "topic": topic,
                })
                continue

            lang = (item.get("programming_language") or "").lower()
            if "python" not in lang:
                skipped_count += 1
                results.append({
                    "submission_id": sid,
                    "problem_id": item.get("problem_id"),
                    "status": "skipped_non_python",
                    "programming_language": item.get("programming_language"),
                })
                continue

            existing_path = self._find_on_github(
                topic=topic,
                problem_id=str(item["problem_id"]),
                title_slug=item["title_slug"],
            )
            if existing_path:
                skipped_count += 1
                results.append({
                    "submission_id": sid,
                    "problem_id": item["problem_id"],
                    "status": "already_exists_on_github",
                    "file_path": existing_path,
                })
                continue

            try:
                code_res = self.leetcode.get_submission_code(sid)
            except (LeetCodeAuthError, LeetCodeClientError) as exc:
                failed_count += 1
                results.append({
                    "submission_id": sid,
                    "problem_id": item["problem_id"],
                    "status": "code_retrieval_failed",
                    "error": str(exc),
                })
                continue

            code = code_res.get("code")
            if not code_res.get("code_available") or not code:
                skipped_count += 1
                results.append({
                    "submission_id": sid,
                    "problem_id": item["problem_id"],
                    "title": item["title"],
                    "status": "skipped_missing_code",
                    "message": "Source code could not be retrieved; nothing was invented or uploaded.",
                })
                continue

            filename = self._build_solution_filename(str(item["problem_id"]), item["title_slug"])
            upload_res = self.github.upload_solution(
                topic=topic,
                filename=filename,
                content=code,
                commit_message=f"Add {item['problem_id']}. {item['title']}",
            )
            uploaded_count += 1
            results.append({
                "submission_id": sid,
                "problem_id": item["problem_id"],
                "title": item["title"],
                "status": "uploaded",
                "file_path": upload_res.get("file_path"),
                "commit_url": upload_res.get("url"),
            })

        return {
            "total_processed": len(results),
            "uploaded_count": uploaded_count,
            "skipped_count": skipped_count,
            "failed_count": failed_count,
            "results": results,
        }

    def _github_repo_url(self) -> str:
        if self.github is not None:
            return f"https://github.com/{self.github.owner}/{self.github.repo}"
        return "https://github.com/TanishTushid/leetcode-topic-wise-solutions"

    def prepare_daily_linkedin_post(
        self,
        day_number: int,
        techniques: dict[str, str] | None = None,
        submission_ids: list[int] | None = None,
        days: int = 7,
    ) -> dict[str, Any]:
        if isinstance(day_number, bool) or not isinstance(day_number, int) or day_number <= 0:
            raise ValueError("day_number must be a positive integer")

        questions: list[dict[str, Any]] = []
        if submission_ids is not None:
            if not isinstance(submission_ids, list) or not submission_ids:
                raise ValueError("submission_ids must be a non-empty list of integers when provided")
            for sid in submission_ids:
                details = self.leetcode.get_submission_details(sid)
                questions.append(
                    {
                        "submission_id": sid,
                        "problem_id": str(details.get("problem_id") or details.get("title_slug")),
                        "title": details.get("title"),
                        "title_slug": details.get("title_slug"),
                        "difficulty": details.get("difficulty"),
                        "topic": map_tags_to_topic(details.get("topic_tags")),
                        "original_submission_date": details.get("original_submission_date"),
                    }
                )
        else:
            questions = self.get_pending_questions(days=days)["questions"]

        if not questions:
            return {
                "has_pending": False,
                "day_number": day_number,
                "submission_ids": [],
                "draft_text": "",
                "awaiting_approval": False,
                "message": "No pending questions found.",
            }

        tech_map = {str(k).strip().lower(): str(v).strip() for k, v in (techniques or {}).items()}
        dates_present = sorted({q["original_submission_date"] for q in questions if q.get("original_submission_date")})

        lines = [
            f"1001 Days of LeetCode | Day {day_number}",
            "",
            f"Problems Solved: {len(questions)}",
            "",
        ]

        topics_used: list[str] = []
        for q in questions:
            pid = str(q["problem_id"])
            slug = q["title_slug"]
            difficulty = q.get("difficulty") or "N/A"
            topic_raw = q.get("topic") or "dsa"
            topic_label = topic_raw.replace("_", " ").title()
            if topic_label not in topics_used:
                topics_used.append(topic_label)

            technique = (
                tech_map.get(pid.lower())
                or tech_map.get(slug)
                or f"Applied {topic_label} concepts"
            )
            date_suffix = (
                f" (Solved: {q['original_submission_date']})"
                if q.get("original_submission_date")
                else ""
            )
            lines.append(
                f"- LC {pid}: {q['title']} [{difficulty} | {topic_label}]{date_suffix} — {technique}"
            )

        lines.extend(
            [
                "",
                f"Topics: {', '.join(topics_used)}",
                f"GitHub Solutions: {self._github_repo_url()}",
                "",
                "#LeetCode #Python #DSA #1001DaysOfCode",
            ]
        )

        return {
            "has_pending": True,
            "day_number": day_number,
            "submission_ids": [q["submission_id"] for q in questions],
            "dates_included": dates_present,
            "questions": questions,
            "draft_text": "\n".join(lines),
            "awaiting_approval": True,
            "message": "Draft generated. Review and approve (approved=True) before publishing.",
        }

    def publish_daily_linkedin_post(
        self,
        text: str,
        approved: bool = False,
        image_path: str | None = None,
    ) -> dict[str, Any]:
        if approved is not True:
            raise ValueError(
                "Explicit user approval (approved=True) is required before publishing to LinkedIn."
            )
        if self.linkedin is None:
            raise RuntimeError("LinkedInTool is not configured on PublishingService")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text cannot be empty")

        publish_res = self.linkedin.publish_image_post(text=text, image_path=image_path)
        if not publish_res.get("success"):
            raise RuntimeError("LinkedIn did not confirm successful publication")

        post_id = (publish_res.get("post") or {}).get("post_id")
        return {
            "success": True,
            "published": True,
            "post_id": post_id,
            "linkedin_result": publish_res,
        }
