import os
import sys
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.leetcode_auth import LeetCodeAuth, LeetCodeAuthError
from src.leetcode_client import (
    LeetCodeClient,
    LeetCodeClientError,
    LeetCodeRateLimitError,
    get_timezone,
)
from src.leetcode_tool import LeetCodeTool

IST = get_timezone("Asia/Kolkata")


def _mock_response(status_code=200, json_data=None, text=""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.text = text
    if json_data is not None:
        resp.json.return_value = json_data
    else:
        resp.json.side_effect = ValueError("No JSON body")
    return resp


class TestLeetCodeAuth(unittest.TestCase):
    def test_missing_username_raises(self):
        with patch.dict(os.environ, {"LEETCODE_USERNAME": ""}, clear=False):
            with self.assertRaises(ValueError):
                LeetCodeAuth()

    def test_repr_hides_secrets_and_requires_session(self):
        auth = LeetCodeAuth(
            username="tanish",
            session_cookie="secret-session-cookie",
            csrf_token="",
        )
        self.assertFalse(auth.is_authenticated)
        self.assertNotIn("secret-session-cookie", repr(auth))
        with self.assertRaises(LeetCodeAuthError):
            auth.require_authenticated()


class TestLeetCodeClientAndTool(unittest.TestCase):
    def setUp(self):
        self.auth = LeetCodeAuth(
            username="Tanish_tushid",
            session_cookie="fake-session",
            csrf_token="fake-csrf",
        )
        self.client = LeetCodeClient(auth=self.auth, timeout=10)
        self.client.session = MagicMock()
        self.tool = LeetCodeTool(client=self.client)

    def test_get_profile(self):
        self.client.session.post.return_value = _mock_response(
            200,
            {
                "data": {
                    "matchedUser": {
                        "username": "Tanish_tushid",
                        "profile": {"realName": "Tanish Tushid", "ranking": 300000},
                        "submitStats": {
                            "acSubmissionNum": [
                                {"difficulty": "All", "count": 422},
                                {"difficulty": "Medium", "count": 193},
                            ]
                        },
                    }
                }
            },
        )
        profile = self.tool.get_profile()
        self.assertEqual(profile["username"], "Tanish_tushid")
        self.assertEqual(profile["solved_counts"]["All"], 422)
        self.assertTrue(profile["authenticated_session"])

    def test_get_today_submissions_pagination_and_ist_date(self):
        ts_day = int(datetime(2026, 12, 26, 10, 0, tzinfo=IST).timestamp())
        ts_prev = int(datetime(2026, 12, 25, 23, 50, tzinfo=IST).timestamp())

        page1 = _mock_response(
            200,
            {
                "data": {
                    "submissionList": {
                        "hasNext": True,
                        "submissions": [
                            {
                                "id": "101",
                                "title": "Delete Node in a Linked List",
                                "titleSlug": "delete-node-in-a-linked-list",
                                "statusDisplay": "Accepted",
                                "lang": "python3",
                                "timestamp": str(ts_day),
                            }
                        ],
                    }
                }
            },
        )
        page2 = _mock_response(
            200,
            {
                "data": {
                    "submissionList": {
                        "hasNext": True,
                        "submissions": [
                            {
                                "id": "100",
                                "title": "Two Sum",
                                "titleSlug": "two-sum",
                                "statusDisplay": "Wrong Answer",
                                "lang": "python3",
                                "timestamp": str(ts_prev),
                            }
                        ],
                    }
                }
            },
        )
        self.client.session.post.side_effect = [page1, page2]

        result = self.tool.get_today_submissions(target_date=date(2026, 12, 26))
        self.assertEqual(result["date"], "2026-12-26")
        self.assertEqual(result["timezone"], "Asia/Kolkata")
        self.assertEqual(result["total_submissions"], 1)
        self.assertEqual(result["accepted_submissions"], 1)
        self.assertEqual(result["submissions"][0]["submission_id"], 101)
        self.assertEqual(self.client.session.post.call_count, 2)

    def test_get_submission_details_and_code(self):
        ts_day = int(datetime(2026, 12, 26, 10, 30, tzinfo=IST).timestamp())
        self.client.session.post.return_value = _mock_response(
            200,
            {
                "data": {
                    "submissionDetails": {
                        "runtimeDisplay": "32 ms",
                        "memoryDisplay": "16.5 MB",
                        "code": "class Solution:\n    pass\n",
                        "timestamp": ts_day,
                        "statusCode": 10,
                        "lang": {"name": "python3"},
                        "question": {
                            "questionId": "237",
                            "questionFrontendId": "237",
                            "title": "Delete Node in a Linked List",
                            "titleSlug": "delete-node-in-a-linked-list",
                            "difficulty": "Medium",
                            "topicTags": [{"name": "Linked List", "slug": "linked-list"}],
                        },
                    }
                }
            },
        )

        details = self.tool.get_submission_details(2224629523)
        self.assertEqual(details["problem_id"], "237")
        self.assertEqual(details["submission_status"], "Accepted")
        self.assertEqual(details["original_submission_date"], "2026-12-26")
        self.assertTrue(details["has_code"])

        code_res = self.tool.get_submission_code(2224629523)
        self.assertTrue(code_res["code_available"])
        self.assertIn("class Solution", code_res["code"])

    def test_rate_limit_auth_and_timeout_errors(self):
        self.client.session.post.return_value = _mock_response(429)
        with self.assertRaises(LeetCodeRateLimitError):
            self.client.get_user_profile()

        self.client.session.post.return_value = _mock_response(403)
        with self.assertRaises(LeetCodeAuthError):
            self.client.get_submission_details(123)

        self.client.session.post.side_effect = requests.Timeout("timed out")
        with self.assertRaises(LeetCodeClientError):
            self.client.get_user_profile()

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            self.tool.get_submission_details(0)
        with self.assertRaises(ValueError):
            self.tool.get_today_submissions("not-a-date")


if __name__ == "__main__":
    unittest.main()
