from collections import defaultdict
import re
from typing import Any

from src.database.repository import DevJourneyRepository
from src.github_tool import GitHubTool
from src.leetcode_auth import LeetCodeAuthError
from src.leetcode_client import LeetCodeClientError
from src.leetcode_tool import LeetCodeTool
from src.linkedin_tool import LinkedInTool


class PublishingService:
    """Manages the multi-day pending questions queue, GitHub/LinkedIn publishing, and history."""

    def __init__(
        self,
        repository: DevJourneyRepository,
        github_tool: GitHubTool | None = None,
        leetcode_tool: LeetCodeTool | None = None,
        linkedin_tool: LinkedInTool | None = None,
    ) -> None:
        self.repo = repository
        self.github = github_tool
        self.leetcode = leetcode_tool
        self.linkedin = linkedin_tool

    def get_pending_questions(self, platform: str | None = None) -> dict[str, Any]:
        if platform is not None:
            platform = platform.strip().lower()
            if platform not in ("github", "linkedin"):
                raise ValueError("platform must be None, 'github', or 'linkedin'")

        raw_rows = self.repo.get_pending_questions(platform=platform)

        # Deduplicate multiple accepted submissions for the same problem,
        # preserving the earliest original_submission_date and preferring rows with source_code.
        by_problem: dict[str, dict[str, Any]] = {}
        for row in raw_rows:
            pid = str(row["problem_id"])
            existing = by_problem.get(pid)
            if existing is None:
                by_problem[pid] = row
                continue

            earliest_date = min(
                existing["original_submission_date"],
                row["original_submission_date"],
            )
            chosen = dict(row) if (row["has_source_code"] and not existing["has_source_code"]) else dict(existing)
            chosen["original_submission_date"] = earliest_date
            by_problem[pid] = chosen

        pending_items = sorted(
            by_problem.values(),
            key=lambda x: (x["original_submission_date"], int(x["submission_id"])),
        )

        grouped_by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in pending_items:
            grouped_by_date[item["original_submission_date"]].append(item)

        github_pending_count = sum(
            1 for item in pending_items if item["github_status"] == "pending"
        )
        linkedin_pending_count = sum(
            1 for item in pending_items if item["linkedin_status"] == "pending"
        )

        return {
            "platform_filter": platform,
            "total_pending": len(pending_items),
            "github_pending_count": github_pending_count,
            "linkedin_pending_count": linkedin_pending_count,
            "dates_represented": sorted(grouped_by_date.keys()),
            "by_date": dict(grouped_by_date),
            "questions": pending_items,
        }

    def mark_questions_published(
        self,
        submission_ids: list[int],
        platform: str,
        github_file_paths: dict[int, str] | None = None,
        github_commit_urls: dict[int, str] | None = None,
        linkedin_post_id: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(submission_ids, list) or not submission_ids:
            raise ValueError("submission_ids must be a non-empty list of integers")

        normalized_platform = platform.strip().lower() if isinstance(platform, str) else ""
        if normalized_platform not in ("github", "linkedin", "both"):
            raise ValueError("platform must be 'github', 'linkedin', or 'both'")

        updated: list[dict[str, Any]] = []
        file_paths = github_file_paths or {}
        commit_urls = github_commit_urls or {}

        for raw_sid in submission_ids:
            if isinstance(raw_sid, bool) or not isinstance(raw_sid, int) or raw_sid <= 0:
                raise ValueError(f"Invalid submission_id: {raw_sid!r}")

            record_info: dict[str, Any] = {"submission_id": raw_sid}
            if normalized_platform in ("github", "both"):
                hist = self.repo.mark_github_published(
                    submission_id=raw_sid,
                    file_path=file_paths.get(raw_sid),
                    commit_url=commit_urls.get(raw_sid),
                    status="uploaded",
                )
                record_info["github_status"] = hist.github_status

            if normalized_platform in ("linkedin", "both"):
                hist = self.repo.mark_linkedin_published(
                    submission_id=raw_sid,
                    post_id=linkedin_post_id,
                    status="published",
                )
                record_info["linkedin_status"] = hist.linkedin_status

            updated.append(record_info)

        return {
            "success": True,
            "platform": normalized_platform,
            "updated_count": len(updated),
            "updated": updated,
        }

    def get_coding_history(self, limit: int = 50, offset: int = 0) -> dict[str, Any]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 200):
            raise ValueError("limit must be an integer between 1 and 200")
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError("offset must be a non-negative integer")
        return self.repo.get_coding_history(limit=limit, offset=offset)

    @staticmethod
    def _build_solution_filename(problem_id: str, title_slug: str) -> str:
        safe_slug = re.sub(r"[^a-z0-9_]+", "_", title_slug.strip().lower().replace("-", "_")).strip("_")
        safe_pid = re.sub(r"[^a-zA-Z0-9]+", "", str(problem_id))
        if safe_pid and not safe_slug.startswith(f"{safe_pid}_"):
            return f"{safe_pid}_{safe_slug}.py"
        return f"{safe_slug}.py"

    def upload_pending_to_github(
        self,
        submission_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        if self.github is None:
            raise RuntimeError("GitHubTool is not configured on PublishingService")

        if submission_ids is not None:
            if not isinstance(submission_ids, list) or not submission_ids:
                raise ValueError("submission_ids must be a non-empty list of integers when provided")
            target_ids = submission_ids
        else:
            pending = self.get_pending_questions(platform="github")
            target_ids = [item["submission_id"] for item in pending["questions"]]

        results: list[dict[str, Any]] = []
        uploaded_count = 0
        skipped_count = 0
        failed_count = 0

        for sid in target_ids:
            if isinstance(sid, bool) or not isinstance(sid, int) or sid <= 0:
                raise ValueError(f"Invalid submission_id: {sid!r}")

            record = self.repo.get_submission_with_problem(sid)
            if not record:
                failed_count += 1
                results.append({"submission_id": sid, "status": "not_found"})
                continue

            if record["submission_status"] != "Accepted":
                skipped_count += 1
                results.append({
                    "submission_id": sid,
                    "problem_id": record["problem_id"],
                    "status": "skipped_not_accepted",
                    "submission_status": record["submission_status"],
                })
                continue

            if record["github_status"] == "uploaded":
                skipped_count += 1
                results.append({
                    "submission_id": sid,
                    "problem_id": record["problem_id"],
                    "status": "already_uploaded",
                    "file_path": record["github_file_path"],
                })
                continue

            topic = record.get("topic")
            if not topic or topic.lower() not in self.github.topic_folders:
                skipped_count += 1
                results.append({
                    "submission_id": sid,
                    "problem_id": record["problem_id"],
                    "title": record["title"],
                    "status": "skipped_unsupported_topic",
                    "topic": topic,
                })
                continue

            lang = (record.get("programming_language") or "").lower()
            if "python" not in lang:
                skipped_count += 1
                results.append({
                    "submission_id": sid,
                    "problem_id": record["problem_id"],
                    "status": "skipped_non_python",
                    "programming_language": record.get("programming_language"),
                })
                continue

            # Check GitHub repository first to prevent duplicate uploads
            slug = record["title_slug"]
            slug_under = slug.replace("-", "_")
            for candidate_slug in (slug_under, f"{record['problem_id']}_{slug_under}"):
                existing = self.github.solution_exists(topic=topic, problem_slug=candidate_slug)
                if existing.get("exists"):
                    existing_path = existing["matches"][0]
                    self.repo.mark_github_published(
                        submission_id=sid,
                        file_path=existing_path,
                        status="uploaded",
                    )
                    skipped_count += 1
                    results.append({
                        "submission_id": sid,
                        "problem_id": record["problem_id"],
                        "status": "already_exists_on_github",
                        "file_path": existing_path,
                    })
                    break
            else:
                code = record.get("source_code")
                if not code and self.leetcode is not None:
                    try:
                        code_res = self.leetcode.get_submission_code(sid)
                        if code_res.get("code_available") and code_res.get("code"):
                            code = code_res["code"]
                            self.repo.update_submission_source_code(sid, code)
                    except (LeetCodeAuthError, LeetCodeClientError) as exc:
                        failed_count += 1
                        results.append({
                            "submission_id": sid,
                            "problem_id": record["problem_id"],
                            "status": "code_retrieval_failed",
                            "error": str(exc),
                        })
                        continue

                if not code:
                    skipped_count += 1
                    results.append({
                        "submission_id": sid,
                        "problem_id": record["problem_id"],
                        "title": record["title"],
                        "status": "skipped_missing_code",
                        "message": "Source code could not be retrieved; nothing was invented or uploaded.",
                    })
                    continue

                filename = self._build_solution_filename(record["problem_id"], slug)
                upload_res = self.github.upload_solution(
                    topic=topic,
                    filename=filename,
                    content=code,
                    commit_message=f"Add {record['problem_id']}. {record['title']}",
                )
                self.repo.mark_github_published(
                    submission_id=sid,
                    file_path=upload_res.get("file_path"),
                    commit_url=upload_res.get("url"),
                    status="uploaded",
                )
                uploaded_count += 1
                results.append({
                    "submission_id": sid,
                    "problem_id": record["problem_id"],
                    "title": record["title"],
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
    ) -> dict[str, Any]:
        if isinstance(day_number, bool) or not isinstance(day_number, int) or day_number <= 0:
            raise ValueError("day_number must be a positive integer")

        pending = self.get_pending_questions(platform="linkedin")
        questions = pending["questions"]
        if submission_ids is not None:
            allowed = set(submission_ids)
            questions = [q for q in questions if q["submission_id"] in allowed]

        if not questions:
            return {
                "has_pending": False,
                "day_number": day_number,
                "submission_ids": [],
                "draft_text": "",
                "awaiting_approval": False,
                "message": "No pending questions for LinkedIn.",
            }

        tech_map = {str(k).strip().lower(): str(v).strip() for k, v in (techniques or {}).items()}
        dates_present = sorted({q["original_submission_date"] for q in questions})
        multi_day = len(dates_present) > 1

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
                if multi_day or len(dates_present) == 1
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

        draft_text = "\n".join(lines)
        return {
            "has_pending": True,
            "day_number": day_number,
            "submission_ids": [q["submission_id"] for q in questions],
            "dates_included": dates_present,
            "questions": questions,
            "draft_text": draft_text,
            "awaiting_approval": True,
            "message": "Draft generated. Review and approve (approved=True) before publishing.",
        }

    def publish_daily_linkedin_post(
        self,
        text: str,
        submission_ids: list[int],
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
        if not isinstance(submission_ids, list) or not submission_ids:
            raise ValueError("submission_ids must be a non-empty list of integers")

        # Prevent repeated LinkedIn publication for already-published submissions
        already_published: list[int] = []
        valid_ids: list[int] = []
        for sid in submission_ids:
            if isinstance(sid, bool) or not isinstance(sid, int) or sid <= 0:
                raise ValueError(f"Invalid submission_id: {sid!r}")
            record = self.repo.get_submission_with_problem(sid)
            if not record:
                raise ValueError(f"Submission {sid} not found in database")
            if record["linkedin_status"] == "published":
                already_published.append(sid)
            else:
                valid_ids.append(sid)

        if not valid_ids:
            return {
                "success": False,
                "published": False,
                "already_published": already_published,
                "message": "All specified submissions are already published on LinkedIn.",
            }

        publish_res = self.linkedin.publish_image_post(text=text, image_path=image_path)
        if not publish_res.get("success"):
            raise RuntimeError("LinkedIn did not confirm successful publication")

        post_id = (publish_res.get("post") or {}).get("post_id")
        self.mark_questions_published(
            submission_ids=valid_ids,
            platform="linkedin",
            linkedin_post_id=post_id,
        )

        return {
            "success": True,
            "published": True,
            "post_id": post_id,
            "marked_submission_ids": valid_ids,
            "skipped_already_published": already_published,
            "linkedin_result": publish_res,
        }
