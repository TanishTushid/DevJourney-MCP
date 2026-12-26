import asyncio
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.linkedin_tool import LinkedInTool
from src import server


def _mock_response(status_code=204, text=""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.text = text
    return resp


class TestLinkedInPostManagement(unittest.TestCase):
    def setUp(self):
        env = {
            "LINKEDIN_ACCESS_TOKEN": "fake-linkedin-token",
            "LINKEDIN_VERSION": "202611",
        }
        self._env_patch = patch.dict(os.environ, env, clear=False)
        self._env_patch.start()
        self.li = LinkedInTool()
        self.li.session = MagicMock()

    def tearDown(self):
        self._env_patch.stop()

    def test_edit_post_success_share_urn(self):
        self.li.session.post.return_value = _mock_response(204)
        urn = "urn:li:share:1234567890"

        result = self.li.edit_post(urn, "  Updated LinkedIn post  ")

        self.assertEqual(
            result,
            {
                "success": True,
                "action": "edited",
                "post_urn": urn,
                "commentary_len": 21,
                "status_code": 204,
                "message": "LinkedIn post updated successfully",
            },
        )

        self.li.session.post.assert_called_once()
        call_args = self.li.session.post.call_args
        self.assertEqual(
            call_args.args[0],
            "https://api.linkedin.com/rest/posts/urn%3Ali%3Ashare%3A1234567890",
        )
        headers = call_args.kwargs["headers"]
        self.assertEqual(headers["Authorization"], "Bearer fake-linkedin-token")
        self.assertEqual(headers["Linkedin-Version"], "202611")
        self.assertEqual(headers["X-Restli-Protocol-Version"], "2.0.0")
        self.assertEqual(headers["X-RestLi-Method"], "PARTIAL_UPDATE")
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(
            call_args.kwargs["json"],
            {"patch": {"$set": {"commentary": "Updated LinkedIn post"}}},
        )

    def test_little_text_escaping_preserves_multiline_and_pipe(self):
        self.li.session.post.return_value = _mock_response(201, "")
        self.li.person_id = "test_sub"
        raw_text = (
            "1001 Days of LeetCode | Day 85 🚀\n\n"
            "Problems Solved: 2\n\n"
            "✅ LC 160: Intersection of Two Linked Lists — Two-pointer switching.\n\n"
            "#LeetCode #Python"
        )
        expected_commentary = (
            "1001 Days of LeetCode \\| Day 85 🚀\n\n"
            "Problems Solved: 2\n\n"
            "✅ LC 160: Intersection of Two Linked Lists — Two-pointer switching.\n\n"
            "\\#LeetCode \\#Python"
        )

        res = self.li.create_post(raw_text)
        self.assertTrue(res["success"])
        sent_payload = self.li.session.post.call_args.kwargs["json"]
        self.assertEqual(sent_payload["commentary"], expected_commentary)

        self.li.session.post.reset_mock()
        self.li.session.post.return_value = _mock_response(201, "")
        pub_res = self.li.publish_image_post(raw_text)
        self.assertTrue(pub_res["success"])
        pub_payload = self.li.session.post.call_args.kwargs["json"]
        self.assertEqual(pub_payload["commentary"], expected_commentary)

        self.li.session.post.reset_mock()
        self.li.session.post.return_value = _mock_response(204, "")
        self.li.edit_post("urn:li:share:12345", raw_text)
        edit_payload = self.li.session.post.call_args.kwargs["json"]
        self.assertEqual(edit_payload["patch"]["$set"]["commentary"], expected_commentary)

    def test_edit_post_success_ugc_post_urn(self):
        self.li.session.post.return_value = _mock_response(200)
        urn = "urn:li:ugcPost:9876543210"

        result = self.li.edit_post(urn, "Updated UGC post")

        self.assertTrue(result["success"])
        self.assertEqual(result["status_code"], 200)
        self.assertEqual(
            self.li.session.post.call_args.args[0],
            "https://api.linkedin.com/rest/posts/urn%3Ali%3AugcPost%3A9876543210",
        )

    def test_edit_post_http_errors(self):
        cases = [
            (401, "Unauthorized", "401"),
            (403, "Forbidden", "w_member_social"),
            (404, "Not found", "404"),
            (500, "Internal Server Error", "500"),
        ]
        for status, body, expected_text in cases:
            with self.subTest(status=status):
                self.li.session.post.return_value = _mock_response(status, body)
                with self.assertRaises(RuntimeError) as ctx:
                    self.li.edit_post("urn:li:share:12345", "New text")
                self.assertIn(expected_text, str(ctx.exception))

    def test_edit_post_invalid_urn_and_empty_text(self):
        for bad_urn in [None, "", "   ", "urn:li:person:abc", "urn:li:share:", "invalid"]:
            with self.subTest(bad_urn=bad_urn):
                with self.assertRaises(ValueError):
                    self.li.edit_post(bad_urn, "Valid text")

        for bad_text in [None, "", "   "]:
            with self.subTest(bad_text=bad_text):
                with self.assertRaises(ValueError):
                    self.li.edit_post("urn:li:share:12345", bad_text)

        self.li.session.post.assert_not_called()

    def test_delete_post_success(self):
        self.li.session.delete.return_value = _mock_response(204)
        urn = "urn:li:share:1234567890"

        result = self.li.delete_post(urn)

        self.assertEqual(
            result,
            {
                "success": True,
                "action": "deleted",
                "post_urn": urn,
                "status_code": 204,
                "message": "LinkedIn post deleted successfully",
            },
        )

        self.li.session.delete.assert_called_once()
        call_args = self.li.session.delete.call_args
        self.assertEqual(
            call_args.args[0],
            "https://api.linkedin.com/rest/posts/urn%3Ali%3Ashare%3A1234567890",
        )
        headers = call_args.kwargs["headers"]
        self.assertEqual(headers["Authorization"], "Bearer fake-linkedin-token")
        self.assertEqual(headers["Linkedin-Version"], "202611")
        self.assertEqual(headers["X-Restli-Protocol-Version"], "2.0.0")

    def test_delete_post_http_errors(self):
        cases = [
            (401, "Unauthorized", "401"),
            (403, "Forbidden", "w_member_social"),
            (404, "Not found", "404"),
            (500, "Server error", "500"),
        ]
        for status, body, expected_text in cases:
            with self.subTest(status=status):
                self.li.session.delete.return_value = _mock_response(status, body)
                result = self.li.delete_post("urn:li:ugcPost:55555")
                self.assertFalse(result["success"])
                self.assertEqual(result["action"], "delete_failed")
                self.assertEqual(result["status_code"], status)
                self.assertEqual(result["post_urn"], "urn:li:ugcPost:55555")
                self.assertIn(expected_text, result["error"])

    def test_delete_post_invalid_urn(self):
        for bad_urn in [None, "", "   ", "urn:li:person:abc", "urn:li:ugcPost:", "not-a-urn"]:
            with self.subTest(bad_urn=bad_urn):
                with self.assertRaises(ValueError):
                    self.li.delete_post(bad_urn)

        self.li.session.delete.assert_not_called()

    def test_mcp_tool_registration(self):
        tools = asyncio.run(server.mcp.list_tools())
        names = [t.name for t in tools]
        self.assertIn("edit_linkedin_post", names)
        self.assertIn("delete_linkedin_post", names)
        self.assertNotIn("get_recent_linkedin_posts", names)

    @patch.object(server, "get_linkedin")
    def test_mcp_tool_wrappers_and_logging(self, mock_get_linkedin):
        mock_li = MagicMock()
        mock_li.edit_post.return_value = {"success": True, "action": "edited"}
        mock_li.delete_post.return_value = {"success": True, "action": "deleted"}
        mock_get_linkedin.return_value = mock_li

        edit_res = server.edit_linkedin_post("urn:li:share:1", "Updated")
        self.assertTrue(edit_res["success"])
        mock_li.edit_post.assert_called_once_with(
            post_urn="urn:li:share:1", new_text="Updated"
        )

        del_res = server.delete_linkedin_post("urn:li:share:1")
        self.assertTrue(del_res["success"])
        mock_li.delete_post.assert_called_once_with(post_urn="urn:li:share:1")

        mock_li.edit_post.side_effect = RuntimeError("edit failed")
        with patch.object(server.logger, "exception") as mock_log:
            with self.assertRaises(RuntimeError):
                server.edit_linkedin_post("urn:li:share:1", "Updated")
            mock_log.assert_called_once()


if __name__ == "__main__":
    unittest.main()
