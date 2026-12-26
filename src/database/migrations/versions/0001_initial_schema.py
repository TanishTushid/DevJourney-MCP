"""Initial DevJourney PostgreSQL schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-26 11:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "problems",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("problem_id", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("title_slug", sa.String(length=255), nullable=False),
        sa.Column("difficulty", sa.String(length=32), nullable=True),
        sa.Column("topic", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_problems_problem_id"), "problems", ["problem_id"], unique=True)
    op.create_index(op.f("ix_problems_title_slug"), "problems", ["title_slug"], unique=True)

    op.create_table(
        "submissions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("submission_id", sa.BigInteger(), nullable=False),
        sa.Column("problem_id", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("title_slug", sa.String(length=255), nullable=False),
        sa.Column("difficulty", sa.String(length=32), nullable=True),
        sa.Column("programming_language", sa.String(length=64), nullable=False),
        sa.Column("submission_status", sa.String(length=64), nullable=False),
        sa.Column("submission_timestamp", sa.BigInteger(), nullable=False),
        sa.Column("original_submission_date", sa.Date(), nullable=False),
        sa.Column("source_code", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_submissions_original_submission_date"), "submissions", ["original_submission_date"], unique=False)
    op.create_index(op.f("ix_submissions_problem_id"), "submissions", ["problem_id"], unique=False)
    op.create_index(op.f("ix_submissions_submission_id"), "submissions", ["submission_id"], unique=True)
    op.create_index(op.f("ix_submissions_submission_status"), "submissions", ["submission_status"], unique=False)
    op.create_index(op.f("ix_submissions_title_slug"), "submissions", ["title_slug"], unique=False)

    op.create_table(
        "publishing_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("submission_id", sa.BigInteger(), nullable=False),
        sa.Column("github_status", sa.String(length=32), nullable=False),
        sa.Column("github_file_path", sa.String(length=512), nullable=True),
        sa.Column("github_commit_url", sa.String(length=512), nullable=True),
        sa.Column("linkedin_status", sa.String(length=32), nullable=False),
        sa.Column("linkedin_post_id", sa.String(length=255), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["submission_id"], ["submissions.submission_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_publishing_history_github_status"), "publishing_history", ["github_status"], unique=False)
    op.create_index(op.f("ix_publishing_history_linkedin_status"), "publishing_history", ["linkedin_status"], unique=False)
    op.create_index(op.f("ix_publishing_history_submission_id"), "publishing_history", ["submission_id"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_publishing_history_submission_id"), table_name="publishing_history")
    op.drop_index(op.f("ix_publishing_history_linkedin_status"), table_name="publishing_history")
    op.drop_index(op.f("ix_publishing_history_github_status"), table_name="publishing_history")
    op.drop_table("publishing_history")

    op.drop_index(op.f("ix_submissions_title_slug"), table_name="submissions")
    op.drop_index(op.f("ix_submissions_submission_status"), table_name="submissions")
    op.drop_index(op.f("ix_submissions_submission_id"), table_name="submissions")
    op.drop_index(op.f("ix_submissions_problem_id"), table_name="submissions")
    op.drop_index(op.f("ix_submissions_original_submission_date"), table_name="submissions")
    op.drop_table("submissions")

    op.drop_index(op.f("ix_problems_title_slug"), table_name="problems")
    op.drop_index(op.f("ix_problems_problem_id"), table_name="problems")
    op.drop_table("problems")
