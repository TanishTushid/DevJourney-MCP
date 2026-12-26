from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, sessionmaker

from src.database.connection import session_scope
from src.database.models import Problem, PublishingHistory, Submission


class DevJourneyRepository:
    """Persistence operations for problems, submissions, and publishing history."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.session_factory = session_factory

    def upsert_problem(
        self,
        problem_id: str,
        title: str,
        title_slug: str,
        difficulty: str | None = None,
        topic: str | None = None,
    ) -> Problem:
        pid = str(problem_id).strip()
        slug = title_slug.strip().lower()
        with session_scope(self.session_factory) as session:
            existing = session.scalar(
                select(Problem).where(
                    or_(Problem.problem_id == pid, Problem.title_slug == slug)
                )
            )
            if existing:
                if difficulty and not existing.difficulty:
                    existing.difficulty = difficulty
                if topic and not existing.topic:
                    existing.topic = topic
                if title and not existing.title:
                    existing.title = title
                session.flush()
                return existing

            problem = Problem(
                problem_id=pid,
                title=title.strip(),
                title_slug=slug,
                difficulty=difficulty,
                topic=topic,
            )
            session.add(problem)
            session.flush()
            return problem

    def get_existing_submission_ids(self, submission_ids: list[int]) -> set[int]:
        if not submission_ids:
            return set()
        with session_scope(self.session_factory) as session:
            rows = session.scalars(
                select(Submission.submission_id).where(
                    Submission.submission_id.in_(submission_ids)
                )
            ).all()
            return set(rows)

    def record_submission(
        self,
        submission_id: int,
        problem_id: str,
        title: str,
        title_slug: str,
        programming_language: str,
        submission_status: str,
        submission_timestamp: int,
        original_submission_date: date,
        difficulty: str | None = None,
        source_code: str | None = None,
        topic: str | None = None,
    ) -> tuple[Submission, bool]:
        """Store a submission idempotently. Returns (submission, created)."""
        pid = str(problem_id).strip()
        slug = title_slug.strip().lower()

        with session_scope(self.session_factory) as session:
            existing = session.scalar(
                select(Submission).where(Submission.submission_id == submission_id)
            )
            if existing:
                if source_code and not existing.source_code:
                    existing.source_code = source_code
                if difficulty and not existing.difficulty:
                    existing.difficulty = difficulty
                session.flush()
                return existing, False

            # Ensure problem metadata exists without duplicating
            problem = session.scalar(
                select(Problem).where(
                    or_(Problem.problem_id == pid, Problem.title_slug == slug)
                )
            )
            if not problem:
                session.add(
                    Problem(
                        problem_id=pid,
                        title=title.strip(),
                        title_slug=slug,
                        difficulty=difficulty,
                        topic=topic,
                    )
                )

            submission = Submission(
                submission_id=submission_id,
                problem_id=pid,
                title=title.strip(),
                title_slug=slug,
                difficulty=difficulty,
                programming_language=programming_language,
                submission_status=submission_status,
                submission_timestamp=submission_timestamp,
                original_submission_date=original_submission_date,
                source_code=source_code,
            )
            session.add(submission)
            session.flush()

            if submission_status == "Accepted":
                session.add(
                    PublishingHistory(
                        submission_id=submission_id,
                        github_status="pending",
                        linkedin_status="pending",
                    )
                )
                session.flush()

            return submission, True

    def update_submission_source_code(
        self, submission_id: int, source_code: str
    ) -> bool:
        if not source_code:
            return False
        with session_scope(self.session_factory) as session:
            sub = session.scalar(
                select(Submission).where(Submission.submission_id == submission_id)
            )
            if not sub or sub.source_code:
                return False
            sub.source_code = source_code
            session.flush()
            return True

    def get_submissions_by_date(self, target_date: date) -> list[Submission]:
        with session_scope(self.session_factory) as session:
            return list(
                session.scalars(
                    select(Submission)
                    .where(Submission.original_submission_date == target_date)
                    .order_by(Submission.submission_timestamp.asc())
                ).all()
            )

    def get_pending_questions(
        self, platform: str | None = None
    ) -> list[dict[str, Any]]:
        """
        Return pending accepted submissions with separate GitHub & LinkedIn statuses.
        `platform` may be None ('github' or 'linkedin' pending), 'github', or 'linkedin'.
        """
        if platform is not None and platform not in ("github", "linkedin"):
            raise ValueError("platform must be None, 'github', or 'linkedin'")

        with session_scope(self.session_factory) as session:
            stmt = (
                select(Submission, PublishingHistory, Problem)
                .join(
                    PublishingHistory,
                    PublishingHistory.submission_id == Submission.submission_id,
                )
                .outerjoin(Problem, Problem.title_slug == Submission.title_slug)
                .where(Submission.submission_status == "Accepted")
            )

            if platform == "github":
                stmt = stmt.where(PublishingHistory.github_status == "pending")
            elif platform == "linkedin":
                stmt = stmt.where(PublishingHistory.linkedin_status == "pending")
            else:
                stmt = stmt.where(
                    or_(
                        PublishingHistory.github_status == "pending",
                        PublishingHistory.linkedin_status == "pending",
                    )
                )

            stmt = stmt.order_by(
                Submission.original_submission_date.asc(),
                Submission.submission_timestamp.asc(),
            )

            rows = session.execute(stmt).all()
            results: list[dict[str, Any]] = []
            for sub, hist, prob in rows:
                results.append(
                    {
                        "submission_id": sub.submission_id,
                        "problem_id": sub.problem_id,
                        "title": sub.title,
                        "title_slug": sub.title_slug,
                        "difficulty": sub.difficulty or (prob.difficulty if prob else None),
                        "topic": prob.topic if prob else None,
                        "programming_language": sub.programming_language,
                        "original_submission_date": sub.original_submission_date.isoformat(),
                        "has_source_code": bool(sub.source_code),
                        "github_status": hist.github_status,
                        "github_file_path": hist.github_file_path,
                        "linkedin_status": hist.linkedin_status,
                        "linkedin_post_id": hist.linkedin_post_id,
                    }
                )
            return results

    def mark_github_published(
        self,
        submission_id: int,
        file_path: str | None = None,
        commit_url: str | None = None,
        status: str = "uploaded",
    ) -> PublishingHistory:
        with session_scope(self.session_factory) as session:
            hist = session.scalar(
                select(PublishingHistory).where(
                    PublishingHistory.submission_id == submission_id
                )
            )
            if not hist:
                raise ValueError(
                    f"No publishing_history record found for submission_id={submission_id}"
                )
            hist.github_status = status
            if file_path is not None:
                hist.github_file_path = file_path
            if commit_url is not None:
                hist.github_commit_url = commit_url
            hist.updated_at = datetime.now(timezone.utc)
            session.flush()
            return hist

    def mark_linkedin_published(
        self,
        submission_id: int,
        post_id: str | None = None,
        status: str = "published",
    ) -> PublishingHistory:
        with session_scope(self.session_factory) as session:
            hist = session.scalar(
                select(PublishingHistory).where(
                    PublishingHistory.submission_id == submission_id
                )
            )
            if not hist:
                raise ValueError(
                    f"No publishing_history record found for submission_id={submission_id}"
                )
            hist.linkedin_status = status
            if post_id is not None:
                hist.linkedin_post_id = post_id
            if status == "published":
                hist.published_at = datetime.now(timezone.utc)
            hist.updated_at = datetime.now(timezone.utc)
            session.flush()
            return hist

    def get_submission_with_problem(self, submission_id: int) -> dict[str, Any] | None:
        with session_scope(self.session_factory) as session:
            row = session.execute(
                select(Submission, PublishingHistory, Problem)
                .outerjoin(
                    PublishingHistory,
                    PublishingHistory.submission_id == Submission.submission_id,
                )
                .outerjoin(Problem, Problem.title_slug == Submission.title_slug)
                .where(Submission.submission_id == submission_id)
            ).first()
            if not row:
                return None
            sub, hist, prob = row
            return {
                "submission_id": sub.submission_id,
                "problem_id": sub.problem_id,
                "title": sub.title,
                "title_slug": sub.title_slug,
                "difficulty": sub.difficulty or (prob.difficulty if prob else None),
                "topic": prob.topic if prob else None,
                "programming_language": sub.programming_language,
                "submission_status": sub.submission_status,
                "original_submission_date": sub.original_submission_date.isoformat(),
                "source_code": sub.source_code,
                "github_status": hist.github_status if hist else None,
                "github_file_path": hist.github_file_path if hist else None,
                "linkedin_status": hist.linkedin_status if hist else None,
            }

    def get_coding_history(
        self, limit: int = 50, offset: int = 0
    ) -> dict[str, Any]:
        with session_scope(self.session_factory) as session:
            total = session.scalar(select(func.count()).select_from(Submission)) or 0
            stmt = (
                select(Submission, PublishingHistory, Problem)
                .outerjoin(
                    PublishingHistory,
                    PublishingHistory.submission_id == Submission.submission_id,
                )
                .outerjoin(Problem, Problem.title_slug == Submission.title_slug)
                .order_by(Submission.submission_timestamp.desc())
                .limit(limit)
                .offset(offset)
            )
            rows = session.execute(stmt).all()
            items: list[dict[str, Any]] = []
            for sub, hist, prob in rows:
                items.append(
                    {
                        "submission_id": sub.submission_id,
                        "problem_id": sub.problem_id,
                        "title": sub.title,
                        "title_slug": sub.title_slug,
                        "difficulty": sub.difficulty or (prob.difficulty if prob else None),
                        "topic": prob.topic if prob else None,
                        "programming_language": sub.programming_language,
                        "submission_status": sub.submission_status,
                        "original_submission_date": sub.original_submission_date.isoformat(),
                        "has_source_code": bool(sub.source_code),
                        "github_status": hist.github_status if hist else None,
                        "github_file_path": hist.github_file_path if hist else None,
                        "linkedin_status": hist.linkedin_status if hist else None,
                        "linkedin_post_id": hist.linkedin_post_id if hist else None,
                    }
                )
            return {"total": total, "limit": limit, "offset": offset, "items": items}
