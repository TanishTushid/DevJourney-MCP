from datetime import date, datetime, timezone

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Problem(Base):
    __tablename__ = "problems"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    problem_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    title_slug: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    difficulty: Mapped[str | None] = mapped_column(String(32), nullable=True)
    topic: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Submission(Base):
    __tablename__ = "submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    submission_id: Mapped[int] = mapped_column(
        BigInteger, unique=True, nullable=False, index=True
    )
    problem_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    title_slug: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    difficulty: Mapped[str | None] = mapped_column(String(32), nullable=True)
    programming_language: Mapped[str] = mapped_column(String(64), nullable=False)
    submission_status: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    submission_timestamp: Mapped[int] = mapped_column(BigInteger, nullable=False)
    original_submission_date: Mapped[date] = mapped_column(
        Date, nullable=False, index=True
    )
    source_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    publishing_history: Mapped["PublishingHistory | None"] = relationship(
        back_populates="submission",
        uselist=False,
        cascade="all, delete-orphan",
    )


class PublishingHistory(Base):
    __tablename__ = "publishing_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    submission_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("submissions.submission_id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    github_status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False, index=True
    )
    github_file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    github_commit_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    linkedin_status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False, index=True
    )
    linkedin_post_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    submission: Mapped[Submission] = relationship(back_populates="publishing_history")
