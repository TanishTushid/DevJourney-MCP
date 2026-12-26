import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.database.connection import (
    DatabaseConfigError,
    create_db_engine,
    create_session_factory,
    init_db,
    normalize_database_url,
)
from src.database.repository import DevJourneyRepository


class TestDatabaseLayer(unittest.TestCase):
    def setUp(self):
        self.engine = create_db_engine("sqlite+pysqlite:///:memory:")
        init_db(self.engine)
        self.session_factory = create_session_factory(self.engine)
        self.repo = DevJourneyRepository(self.session_factory)

    def tearDown(self):
        self.engine.dispose()

    def test_normalize_database_url(self):
        self.assertEqual(
            normalize_database_url("postgres://user:pass@host:5432/db"),
            "postgresql+psycopg://user:pass@host:5432/db",
        )
        self.assertEqual(
            normalize_database_url("postgresql://user:pass@host:5432/db"),
            "postgresql+psycopg://user:pass@host:5432/db",
        )
        self.assertEqual(
            normalize_database_url("postgresql+psycopg://user:pass@host:5432/db"),
            "postgresql+psycopg://user:pass@host:5432/db",
        )
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            with self.assertRaises(DatabaseConfigError):
                normalize_database_url()

    def test_record_submission_idempotency_and_no_duplicate_code(self):
        sub1, created1 = self.repo.record_submission(
            submission_id=1001,
            problem_id="160",
            title="Intersection of Two Linked Lists",
            title_slug="intersection-of-two-linked-lists",
            programming_language="python3",
            submission_status="Accepted",
            submission_timestamp=1798210000,
            original_submission_date=date(2026, 12, 25),
            difficulty="Easy",
            source_code="class Solution: pass",
            topic="linked_list",
        )
        self.assertTrue(created1)
        self.assertEqual(sub1.submission_id, 1001)

        # Recording the same submission_id again must not duplicate or overwrite code
        sub2, created2 = self.repo.record_submission(
            submission_id=1001,
            problem_id="160",
            title="Intersection of Two Linked Lists",
            title_slug="intersection-of-two-linked-lists",
            programming_language="python3",
            submission_status="Accepted",
            submission_timestamp=1798210000,
            original_submission_date=date(2026, 12, 25),
            difficulty="Easy",
            source_code="DIFFERENT CODE SHOULD NOT OVERWRITE",
            topic="linked_list",
        )
        self.assertFalse(created2)
        self.assertEqual(sub2.source_code, "class Solution: pass")

        # Non-accepted submission should not be added to pending queue
        _, created3 = self.repo.record_submission(
            submission_id=1002,
            problem_id="234",
            title="Palindrome Linked List",
            title_slug="palindrome-linked-list",
            programming_language="python3",
            submission_status="Wrong Answer",
            submission_timestamp=1798210500,
            original_submission_date=date(2026, 12, 25),
            difficulty="Easy",
            topic="linked_list",
        )
        self.assertTrue(created3)

        pending = self.repo.get_pending_questions()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["problem_id"], "160")

    def test_separate_github_and_linkedin_pending_statuses(self):
        self.repo.record_submission(
            submission_id=2001,
            problem_id="237",
            title="Delete Node in a Linked List",
            title_slug="delete-node-in-a-linked-list",
            programming_language="python3",
            submission_status="Accepted",
            submission_timestamp=1798210975,
            original_submission_date=date(2026, 12, 26),
            difficulty="Medium",
            source_code="class Solution: pass",
            topic="linked_list",
        )

        # Upload to GitHub only -> still pending for LinkedIn
        self.repo.mark_github_published(
            2001,
            file_path="Linked_List/delete_node_in_a_linked_list.py",
            commit_url="https://github.com/TanishTushid/leetcode-topic-wise-solutions/commit/abc",
        )
        self.assertEqual(len(self.repo.get_pending_questions(platform="github")), 0)
        li_pending = self.repo.get_pending_questions(platform="linkedin")
        self.assertEqual(len(li_pending), 1)
        self.assertEqual(li_pending[0]["github_status"], "uploaded")
        self.assertEqual(li_pending[0]["linkedin_status"], "pending")

        # Now mark LinkedIn published -> no longer pending anywhere, history preserved
        self.repo.mark_linkedin_published(2001, post_id="urn:li:share:999")
        self.assertEqual(len(self.repo.get_pending_questions()), 0)
        history = self.repo.get_coding_history()
        self.assertEqual(history["total"], 1)
        self.assertEqual(history["items"][0]["linkedin_post_id"], "urn:li:share:999")

    def test_alembic_upgrade_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_alembic.db"
            cfg = Config(str(BASE_DIR / "alembic.ini"))
            cfg.set_main_option("sqlalchemy.url", f"sqlite+pysqlite:///{db_path}")
            command.upgrade(cfg, "head")

            eng = create_db_engine(f"sqlite+pysqlite:///{db_path}")
            tables = set(inspect(eng).get_table_names())
            eng.dispose()
            self.assertTrue({"problems", "submissions", "publishing_history"}.issubset(tables))


if __name__ == "__main__":
    unittest.main()
