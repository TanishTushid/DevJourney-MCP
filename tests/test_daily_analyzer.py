import sys
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import MagicMock

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.daily_analyzer import DailyAnalyzer, map_tags_to_topic
from src.database.connection import create_db_engine, create_session_factory, init_db
from src.database.repository import DevJourneyRepository
from src.leetcode_auth import LeetCodeAuthError
from src.leetcode_client import get_timezone
from src.services.submission_service import SubmissionService

IST = get_timezone("Asia/Kolkata")


class TestDailyAnalyzerAndSubmissionService(unittest.TestCase):
    def setUp(self):
        self.engine = create_db_engine("sqlite+pysqlite:///:memory:")
        init_db(self.engine)
        self.repo = DevJourneyRepository(create_session_factory(self.engine))
        self.analyzer = DailyAnalyzer()

    def tearDown(self):
        self.engine.dispose()

    def test_groups_attempts_and_distinguishes_accepted_vs_unique_solved(self):
        d = date(2026, 12, 26)
        ts1 = int(datetime(2026, 12, 26, 9, 0, tzinfo=IST).timestamp())
        ts2 = int(datetime(2026, 12, 26, 9, 5, tzinfo=IST).timestamp())
        ts3 = int(datetime(2026, 12, 26, 9, 10, tzinfo=IST).timestamp())
        ts4 = int(datetime(2026, 12, 26, 10, 0, tzinfo=IST).timestamp())
        ts_other_day = int(datetime(2026, 12, 25, 23, 55, tzinfo=IST).timestamp())

        raw = [
            {"id": "1", "title": "Intersection of Two Linked Lists", "titleSlug": "intersection-of-two-linked-lists", "statusDisplay": "Wrong Answer", "lang": "python3", "timestamp": str(ts1)},
            {"id": "2", "title": "Intersection of Two Linked Lists", "titleSlug": "intersection-of-two-linked-lists", "statusDisplay": "Accepted", "lang": "python3", "timestamp": str(ts2)},
            {"id": "3", "title": "Intersection of Two Linked Lists", "titleSlug": "intersection-of-two-linked-lists", "statusDisplay": "Accepted", "lang": "python3", "timestamp": str(ts3)},
            {"id": "4", "title": "Palindrome Linked List", "titleSlug": "palindrome-linked-list", "statusDisplay": "Time Limit Exceeded", "lang": "python3", "timestamp": str(ts4)},
            {"id": "5", "title": "Old Problem", "titleSlug": "old-problem", "statusDisplay": "Accepted", "lang": "python3", "timestamp": str(ts_other_day)},
        ]

        summary = self.analyzer.analyze(raw, target_date=d)
        self.assertEqual(summary["total_submissions"], 4)
        self.assertEqual(summary["accepted_submissions"], 2)
        self.assertEqual(summary["failed_submissions"], 2)
        self.assertEqual(summary["unique_problems_attempted"], 2)
        self.assertEqual(summary["unique_problems_solved"], 1)

    def test_submission_service_persists_new_and_skips_existing(self):
        d = date(2026, 12, 26)
        ts = int(datetime(2026, 12, 26, 11, 0, tzinfo=IST).timestamp())

        mock_leetcode = MagicMock()
        mock_leetcode.client.auth.is_authenticated = True
        mock_leetcode.client.get_submissions_for_date.return_value = [
            {
                "id": "5001",
                "title": "Delete Node in a Linked List",
                "titleSlug": "delete-node-in-a-linked-list",
                "statusDisplay": "Accepted",
                "lang": "python3",
                "timestamp": str(ts),
            }
        ]
        mock_leetcode.client.get_submission_details.return_value = {
            "code": "class Solution: pass",
            "question": {
                "questionFrontendId": "237",
                "difficulty": "Medium",
                "topicTags": [{"slug": "linked-list"}],
            },
        }

        service = SubmissionService(mock_leetcode, self.repo)
        res1 = service.analyze_daily_activity(target_date=d)
        self.assertEqual(res1["persistence"]["new_submissions_stored"], 1)
        self.assertEqual(res1["persistence"]["already_stored"], 0)
        self.assertEqual(res1["pending_count"], 1)
        self.assertEqual(res1["pending_questions"][0]["original_submission_date"], "2026-12-26")

        # Second run detects previously stored submission without re-fetching details
        mock_leetcode.client.get_submission_details.reset_mock()
        res2 = service.analyze_daily_activity(target_date=d)
        self.assertEqual(res2["persistence"]["new_submissions_stored"], 0)
        self.assertEqual(res2["persistence"]["already_stored"], 1)
        mock_leetcode.client.get_submission_details.assert_not_called()

    def test_submission_service_fallback_when_details_auth_fails(self):
        d = date(2026, 12, 26)
        ts = int(datetime(2026, 12, 26, 12, 0, tzinfo=IST).timestamp())

        mock_leetcode = MagicMock()
        mock_leetcode.client.auth.is_authenticated = True
        mock_leetcode.client.get_submissions_for_date.return_value = [
            {
                "id": "6001",
                "title": "Two Sum",
                "titleSlug": "two-sum",
                "statusDisplay": "Accepted",
                "lang": "python3",
                "timestamp": str(ts),
            }
        ]
        mock_leetcode.client.get_submission_details.side_effect = LeetCodeAuthError("expired")
        mock_leetcode.client.get_question_data.return_value = {
            "questionFrontendId": "1",
            "difficulty": "Easy",
            "topicTags": [{"slug": "hash-table"}],
        }

        service = SubmissionService(mock_leetcode, self.repo)
        res = service.analyze_daily_activity(target_date=d)
        self.assertEqual(res["persistence"]["new_submissions_stored"], 1)
        self.assertEqual(res["pending_questions"][0]["problem_id"], "1")
        self.assertEqual(res["pending_questions"][0]["topic"], "hashing")
        self.assertFalse(res["pending_questions"][0]["has_source_code"])

    def test_tag_mapping(self):
        self.assertEqual(map_tags_to_topic(["array", "hash-table"]), "hashing")
        self.assertEqual(map_tags_to_topic(["binary-search"]), "searching")


if __name__ == "__main__":
    unittest.main()
