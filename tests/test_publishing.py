import asyncio
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src import server
from src.database.connection import create_db_engine, create_session_factory, init_db
from src.database.repository import DevJourneyRepository
from src.services.publishing_service import PublishingService


class TestPendingQuestionsQueue(unittest.TestCase):
    def setUp(self):
        self.engine = create_db_engine("sqlite+pysqlite:///:memory:")
        init_db(self.engine)
        self.repo = DevJourneyRepository(create_session_factory(self.engine))
        self.service = PublishingService(self.repo)

        # Day 86: LC 160 & LC 234
        self.repo.record_submission(
            submission_id=101,
            problem_id="160",
            title="Intersection of Two Linked Lists",
            title_slug="intersection-of-two-linked-lists",
            programming_language="python3",
            submission_status="Accepted",
            submission_timestamp=1798120000,
            original_submission_date=date(2026, 12, 24),
            difficulty="Easy",
            source_code="class Solution: pass",
            topic="linked_list",
        )
        self.repo.record_submission(
            submission_id=102,
            problem_id="234",
            title="Palindrome Linked List",
            title_slug="palindrome-linked-list",
            programming_language="python3",
            submission_status="Accepted",
            submission_timestamp=1798120500,
            original_submission_date=date(2026, 12, 24),
            difficulty="Easy",
            source_code="class Solution: pass",
            topic="linked_list",
        )
        # Day 87: LC 237
        self.repo.record_submission(
            submission_id=103,
            problem_id="237",
            title="Delete Node in a Linked List",
            title_slug="delete-node-in-a-linked-list",
            programming_language="python3",
            submission_status="Accepted",
            submission_timestamp=1798210975,
            original_submission_date=date(2026, 12, 25),
            difficulty="Medium",
            source_code="class Solution: pass",
            topic="linked_list",
        )

    def tearDown(self):
        self.engine.dispose()

    def test_multi_day_pending_queue_preserves_original_dates(self):
        res = self.service.get_pending_questions()
        self.assertEqual(res["total_pending"], 3)
        self.assertEqual(res["github_pending_count"], 3)
        self.assertEqual(res["linkedin_pending_count"], 3)
        self.assertEqual(res["dates_represented"], ["2026-12-24", "2026-12-25"])
        self.assertEqual(len(res["by_date"]["2026-12-24"]), 2)
        self.assertEqual(len(res["by_date"]["2026-12-25"]), 1)

    def test_separate_github_and_linkedin_marking(self):
        # Mark all 3 uploaded to GitHub
        mark_gh = self.service.mark_questions_published(
            submission_ids=[101, 102, 103],
            platform="github",
            github_file_paths={
                101: "Linked_List/intersection_of_two_linked_lists.py",
                102: "Linked_List/palindrome_linked_list.py",
                103: "Linked_List/delete_node_in_a_linked_list.py",
            },
        )
        self.assertEqual(mark_gh["updated_count"], 3)

        # GitHub pending is 0, LinkedIn pending is still 3
        self.assertEqual(self.service.get_pending_questions(platform="github")["total_pending"], 0)
        li_pending = self.service.get_pending_questions(platform="linkedin")
        self.assertEqual(li_pending["total_pending"], 3)

        # Now mark all 3 published on LinkedIn
        mark_li = self.service.mark_questions_published(
            submission_ids=[101, 102, 103],
            platform="linkedin",
            linkedin_post_id="urn:li:share:878787",
        )
        self.assertEqual(mark_li["updated_count"], 3)
        self.assertEqual(self.service.get_pending_questions()["total_pending"], 0)

        history = self.service.get_coding_history()
        self.assertEqual(history["total"], 3)

    def test_validation_guards(self):
        with self.assertRaises(ValueError):
            self.service.get_pending_questions(platform="twitter")
        with self.assertRaises(ValueError):
            self.service.mark_questions_published([], platform="github")
        with self.assertRaises(ValueError):
            self.service.get_coding_history(limit=0)

    def test_mcp_leetcode_tools_registered_and_callable(self):
        tools = asyncio.run(server.mcp.list_tools())
        names = {t.name for t in tools}
        expected = {
            "get_leetcode_profile",
            "get_today_submissions",
            "get_submission_details",
            "get_submission_code",
            "get_pending_questions",
            "analyze_daily_activity",
            "mark_questions_published",
            "get_coding_history",
        }
        self.assertTrue(expected.issubset(names), f"Missing tools: {expected - names}")

        with patch.object(server, "get_publishing_service", return_value=self.service):
            pending = server.get_pending_questions()
            self.assertEqual(pending["total_pending"], 3)
            history = server.get_coding_history(limit=10, offset=0)
            self.assertEqual(history["total"], 3)

    def test_github_upload_automation_and_duplicate_prevention(self):
        mock_gh = MagicMock()
        mock_gh.topic_folders = {"linked_list": "Linked_List"}
        mock_gh.solution_exists.return_value = {"exists": False, "matches": []}
        mock_gh.upload_solution.return_value = {
            "success": True,
            "file_path": "Linked_List/160_intersection_of_two_linked_lists.py",
            "url": "https://github.com/TanishTushid/leetcode-topic-wise-solutions/blob/main/Linked_List/160_intersection_of_two_linked_lists.py",
        }

        svc = PublishingService(self.repo, github_tool=mock_gh)
        res = svc.upload_pending_to_github(submission_ids=[101])
        self.assertEqual(res["uploaded_count"], 1)
        mock_gh.upload_solution.assert_called_once()

        # Second attempt for 101 is skipped via DB status
        mock_gh.upload_solution.reset_mock()
        res2 = svc.upload_pending_to_github(submission_ids=[101])
        self.assertEqual(res2["skipped_count"], 1)
        self.assertEqual(res2["results"][0]["status"], "already_uploaded")
        mock_gh.upload_solution.assert_not_called()

        # 102 already exists on GitHub -> marks uploaded without calling upload_solution
        mock_gh.solution_exists.return_value = {
            "exists": True,
            "matches": ["Linked_List/palindrome_linked_list.py"],
        }
        res3 = svc.upload_pending_to_github(submission_ids=[102])
        self.assertEqual(res3["skipped_count"], 1)
        self.assertEqual(res3["results"][0]["status"], "already_exists_on_github")
        mock_gh.upload_solution.assert_not_called()

    def test_github_skips_missing_code_and_non_accepted(self):
        self.repo.record_submission(
            submission_id=104,
            problem_id="999",
            title="No Code Problem",
            title_slug="no-code-problem",
            programming_language="python3",
            submission_status="Accepted",
            submission_timestamp=1798212000,
            original_submission_date=date(2026, 12, 25),
            difficulty="Easy",
            source_code=None,
            topic="linked_list",
        )
        self.repo.record_submission(
            submission_id=105,
            problem_id="998",
            title="Failed Problem",
            title_slug="failed-problem",
            programming_language="python3",
            submission_status="Wrong Answer",
            submission_timestamp=1798212100,
            original_submission_date=date(2026, 12, 25),
            difficulty="Easy",
            source_code="class Solution: pass",
            topic="linked_list",
        )

        mock_gh = MagicMock()
        mock_gh.topic_folders = {"linked_list": "Linked_List"}
        mock_gh.solution_exists.return_value = {"exists": False, "matches": []}

        mock_lc = MagicMock()
        mock_lc.get_submission_code.return_value = {"code_available": False, "code": None}

        svc = PublishingService(self.repo, github_tool=mock_gh, leetcode_tool=mock_lc)
        res = svc.upload_pending_to_github(submission_ids=[104, 105])
        self.assertEqual(res["uploaded_count"], 0)
        self.assertEqual(res["skipped_count"], 2)
        self.assertEqual(res["results"][0]["status"], "skipped_missing_code")
        self.assertEqual(res["results"][1]["status"], "skipped_not_accepted")
        mock_gh.upload_solution.assert_not_called()

    def test_prepare_and_publish_daily_linkedin_post_requires_approval(self):
        mock_gh = MagicMock(owner="TanishTushid", repo="leetcode-topic-wise-solutions")
        mock_li = MagicMock()
        mock_li.publish_image_post.return_value = {
            "success": True,
            "image": None,
            "post": {"success": True, "post_id": "urn:li:share:909090"},
        }

        svc = PublishingService(self.repo, github_tool=mock_gh, linkedin_tool=mock_li)
        draft = svc.prepare_daily_linkedin_post(
            day_number=87,
            techniques={"160": "Two-pointer switching", "237": "Copy next node value"},
        )
        self.assertTrue(draft["has_pending"])
        self.assertTrue(draft["awaiting_approval"])
        self.assertEqual(draft["submission_ids"], [101, 102, 103])
        self.assertIn("Day 87", draft["draft_text"])
        self.assertIn("2026-12-24", draft["draft_text"])
        self.assertIn("2026-12-25", draft["draft_text"])
        self.assertIn("Two-pointer switching", draft["draft_text"])
        self.assertIn("https://github.com/TanishTushid/leetcode-topic-wise-solutions", draft["draft_text"])

        # Must refuse without explicit approval
        with self.assertRaises(ValueError):
            svc.publish_daily_linkedin_post(
                text=draft["draft_text"],
                submission_ids=draft["submission_ids"],
                approved=False,
            )
        mock_li.publish_image_post.assert_not_called()
        self.assertEqual(svc.get_pending_questions(platform="linkedin")["total_pending"], 3)

        # Publishes with approved=True and updates DB
        pub = svc.publish_daily_linkedin_post(
            text=draft["draft_text"],
            submission_ids=draft["submission_ids"],
            approved=True,
        )
        self.assertTrue(pub["published"])
        self.assertEqual(pub["post_id"], "urn:li:share:909090")
        self.assertEqual(svc.get_pending_questions(platform="linkedin")["total_pending"], 0)

        # Retrying does not publish again
        mock_li.publish_image_post.reset_mock()
        dup = svc.publish_daily_linkedin_post(
            text=draft["draft_text"],
            submission_ids=draft["submission_ids"],
            approved=True,
        )
        self.assertFalse(dup["published"])
        mock_li.publish_image_post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
