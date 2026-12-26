import asyncio
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src import server
from src.leetcode_client import get_timezone
from src.services.publishing_service import PublishingService

IST = get_timezone("Asia/Kolkata")


class TestStatelessPublishingService(unittest.TestCase):
    def setUp(self):
        now = datetime.now(IST)
        ts_today = int(now.timestamp())
        ts_yesterday = ts_today - 86400

        self.mock_leetcode = MagicMock()
        self.mock_leetcode.client.auth.is_authenticated = True
        self.mock_leetcode.client.get_submissions_page.return_value = {
            "has_next": False,
            "submissions": [
                {
                    "id": "101",
                    "title": "Intersection of Two Linked Lists",
                    "titleSlug": "intersection-of-two-linked-lists",
                    "statusDisplay": "Accepted",
                    "lang": "python3",
                    "timestamp": str(ts_yesterday),
                },
                {
                    "id": "103",
                    "title": "Delete Node in a Linked List",
                    "titleSlug": "delete-node-in-a-linked-list",
                    "statusDisplay": "Accepted",
                    "lang": "python3",
                    "timestamp": str(ts_today),
                },
            ],
        }

        def fake_question_data(slug):
            mapping = {
                "intersection-of-two-linked-lists": {
                    "questionFrontendId": "160",
                    "difficulty": "Easy",
                    "topicTags": [{"slug": "linked-list"}],
                },
                "delete-node-in-a-linked-list": {
                    "questionFrontendId": "237",
                    "difficulty": "Medium",
                    "topicTags": [{"slug": "linked-list"}],
                },
            }
            return mapping[slug]

        self.mock_leetcode.client.get_question_data.side_effect = fake_question_data

        self.mock_github = MagicMock()
        self.mock_github.owner = "TanishTushid"
        self.mock_github.repo = "leetcode-topic-wise-solutions"
        self.mock_github.topic_folders = {"linked_list": "Linked_List"}
        self.mock_github.solution_exists.return_value = {"exists": False, "matches": []}

        self.mock_linkedin = MagicMock()
        self.mock_linkedin.publish_image_post.return_value = {
            "success": True,
            "image": None,
            "post": {"success": True, "post_id": "urn:li:share:909090"},
        }

        self.service = PublishingService(
            leetcode_tool=self.mock_leetcode,
            github_tool=self.mock_github,
            linkedin_tool=self.mock_linkedin,
        )

    def test_get_pending_questions_checks_github_and_preserves_dates(self):
        # 160 already on GitHub, 237 still pending
        def fake_exists(topic, problem_slug):
            if "intersection" in problem_slug:
                return {"exists": True, "matches": ["Linked_List/160_intersection_of_two_linked_lists.py"]}
            return {"exists": False, "matches": []}

        self.mock_github.solution_exists.side_effect = fake_exists
        res = self.service.get_pending_questions(days=7)
        self.assertEqual(res["total_pending"], 1)
        self.assertEqual(res["already_on_github_count"], 1)
        self.assertEqual(res["questions"][0]["problem_id"], "237")

    def test_github_upload_automation_and_missing_code(self):
        self.mock_leetcode.get_submission_code.side_effect = [
            {"code_available": True, "code": "class Solution: pass"},
            {"code_available": False, "code": None},
        ]
        self.mock_github.upload_solution.return_value = {
            "success": True,
            "file_path": "Linked_List/160_intersection_of_two_linked_lists.py",
            "url": "https://github.com/TanishTushid/leetcode-topic-wise-solutions/blob/main/Linked_List/160_intersection_of_two_linked_lists.py",
        }

        res = self.service.upload_pending_to_github(days=7)
        self.assertEqual(res["uploaded_count"], 1)
        self.assertEqual(res["skipped_count"], 1)
        self.assertEqual(res["results"][0]["status"], "uploaded")
        self.assertEqual(res["results"][1]["status"], "skipped_missing_code")

    def test_prepare_and_publish_linkedin_post_requires_approval(self):
        draft = self.service.prepare_daily_linkedin_post(
            day_number=87,
            techniques={"160": "Two-pointer switching"},
        )
        self.assertTrue(draft["has_pending"])
        self.assertTrue(draft["awaiting_approval"])
        self.assertIn("Day 87", draft["draft_text"])
        self.assertIn("Two-pointer switching", draft["draft_text"])

        with self.assertRaises(ValueError):
            self.service.publish_daily_linkedin_post(text=draft["draft_text"], approved=False)
        self.mock_linkedin.publish_image_post.assert_not_called()

        pub = self.service.publish_daily_linkedin_post(text=draft["draft_text"], approved=True)
        self.assertTrue(pub["published"])
        self.assertEqual(pub["post_id"], "urn:li:share:909090")

    def test_get_coding_history(self):
        res = self.service.get_coding_history(limit=20, offset=0)
        self.assertEqual(res["count"], 2)
        self.assertEqual(res["items"][0]["submission_id"], 101)

    def test_mcp_tools_registered_without_database(self):
        tools = asyncio.run(server.mcp.list_tools())
        names = {t.name for t in tools}
        expected = {
            "get_leetcode_profile",
            "get_today_submissions",
            "get_submission_details",
            "get_submission_code",
            "analyze_daily_activity",
            "get_pending_questions",
            "get_coding_history",
            "upload_pending_solutions_to_github",
            "prepare_daily_linkedin_post",
            "publish_daily_linkedin_post",
        }
        self.assertTrue(expected.issubset(names), f"Missing tools: {expected - names}")
        self.assertNotIn("mark_questions_published", names)

        with patch.object(server, "get_publishing_service", return_value=self.service):
            history = server.get_coding_history(limit=20, offset=0)
            self.assertEqual(history["count"], 2)


if __name__ == "__main__":
    unittest.main()
