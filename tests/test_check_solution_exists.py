import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.github_tool import GitHubTool
from src import server


def _mock_response(status_code=200, json_data=None, text="", headers=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.text = text
    resp.headers = headers or {}
    if json_data is not None:
        resp.json.return_value = json_data
    else:
        resp.json.side_effect = ValueError("No JSON body")
    return resp


class TestSolutionExists(unittest.TestCase):
    def setUp(self):
        env = {
            "GITHUB_TOKEN": "fake-token",
            "GITHUB_USERNAME": "TanishTushid",
            "GITHUB_REPO": "leetcode-topic-wise-solutions",
            "GITHUB_BRANCH": "main",
        }
        self._env_patch = patch.dict(os.environ, env, clear=False)
        self._env_patch.start()
        self.gh = GitHubTool()

    def tearDown(self):
        self._env_patch.stop()

    @patch("src.github_tool.requests.get")
    def test_exact_match(self, mock_get):
        mock_get.return_value = _mock_response(
            200,
            json_data=[
                {"name": "longest_substring.py", "path": "Sliding_window/longest_substring.py", "type": "file"},
                {"name": "min_window.py", "path": "Sliding_window/min_window.py", "type": "file"},
            ],
        )

        result = self.gh.solution_exists("Sliding_window", "longest_substring")

        self.assertEqual(
            result,
            {
                "exists": True,
                "topic": "Sliding_window",
                "problem_slug": "longest_substring",
                "matches": ["Sliding_window/longest_substring.py"],
                "branch": "main",
            },
        )
        called_url = mock_get.call_args.args[0]
        self.assertTrue(called_url.endswith("/contents/Sliding_window"))
        self.assertEqual(mock_get.call_args.kwargs["params"], {"ref": "main"})

    @patch("src.github_tool.requests.get")
    def test_case_hyphen_folder_and_slug_normalization(self, mock_get):
        mock_get.return_value = _mock_response(
            200,
            json_data=[
                {"name": "longest_substring.py", "path": "Sliding_window/longest_substring.py", "type": "file"},
                {"name": "Longest-Substring.cpp", "path": "Sliding_window/Longest-Substring.cpp", "type": "file"},
                {"name": "longest_substring", "path": "Sliding_window/longest_substring", "type": "dir"},
                {"name": "longest_substring_two.py", "path": "Sliding_window/longest_substring_two.py", "type": "file"},
            ],
        )

        result = self.gh.solution_exists("  sliding-window/ ", "/Longest-Substring.py/")

        self.assertEqual(
            result,
            {
                "exists": True,
                "topic": "Sliding_window",
                "problem_slug": "longest-substring",
                "matches": [
                    "Sliding_window/Longest-Substring.cpp",
                    "Sliding_window/longest_substring",
                    "Sliding_window/longest_substring.py",
                ],
                "branch": "main",
            },
        )

    @patch("src.github_tool.requests.get")
    def test_missing_folder_404(self, mock_get):
        mock_get.return_value = _mock_response(404, json_data={"message": "Not Found"})

        result = self.gh.solution_exists("graphs", "number_of_islands.py")

        self.assertEqual(
            result,
            {
                "exists": False,
                "topic": "graphs",
                "problem_slug": "number_of_islands",
                "matches": [],
                "branch": "main",
            },
        )

    @patch("src.github_tool.requests.get")
    def test_missing_file_in_existing_folder(self, mock_get):
        mock_get.return_value = _mock_response(
            200,
            json_data=[
                {"name": "two_sum_ii.py", "path": "Hashing/two_sum_ii.py", "type": "file"},
            ],
        )

        result = self.gh.solution_exists("hashing", "two_sum")

        self.assertFalse(result["exists"])
        self.assertEqual(result["matches"], [])

    @patch("src.github_tool.requests.get")
    def test_auth_error_401(self, mock_get):
        mock_get.return_value = _mock_response(401, json_data={"message": "Bad credentials"})

        with self.assertRaises(PermissionError) as ctx:
            self.gh.solution_exists("hashing", "two_sum")

        self.assertIn("401", str(ctx.exception))
        self.assertIn("Bad credentials", str(ctx.exception))

    @patch("src.github_tool.requests.get")
    def test_rate_limit_error_403(self, mock_get):
        mock_get.return_value = _mock_response(
            403,
            json_data={"message": "API rate limit exceeded"},
            headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1700000000"},
        )

        with self.assertRaises(RuntimeError) as ctx:
            self.gh.solution_exists("hashing", "two_sum")

        self.assertIn("rate limit", str(ctx.exception).lower())
        self.assertIn("1700000000", str(ctx.exception))

    @patch("src.github_tool.requests.get")
    def test_forbidden_error_403(self, mock_get):
        mock_get.return_value = _mock_response(
            403,
            json_data={"message": "Resource not accessible by personal access token"},
            headers={"X-RateLimit-Remaining": "4999"},
        )

        with self.assertRaises(RuntimeError) as ctx:
            self.gh.solution_exists("hashing", "two_sum")

        self.assertIn("403", str(ctx.exception))

    def test_invalid_inputs(self):
        for bad_topic in ["", "   ", "/", None]:
            with self.assertRaises(ValueError):
                self.gh.solution_exists(bad_topic, "two_sum")
        for bad_slug in ["", "   ", "/", None]:
            with self.assertRaises(ValueError):
                self.gh.solution_exists("hashing", bad_slug)

    @patch.object(server, "get_github")
    def test_mcp_tool_wrapper_and_logging(self, mock_get_github):
        mock_gh = MagicMock()
        mock_gh.solution_exists.return_value = {
            "exists": True,
            "topic": "Hashing",
            "problem_slug": "two_sum",
            "matches": ["Hashing/two_sum.py"],
            "branch": "main",
        }
        mock_get_github.return_value = mock_gh

        res = server.check_solution_exists("hashing", "two_sum")
        self.assertTrue(res["exists"])
        mock_gh.solution_exists.assert_called_once_with(topic="hashing", problem_slug="two_sum")

        mock_gh.solution_exists.side_effect = RuntimeError("boom")
        with patch.object(server.logger, "exception") as mock_log:
            with self.assertRaises(RuntimeError):
                server.check_solution_exists("hashing", "two_sum")
            mock_log.assert_called_once()


if __name__ == "__main__":
    unittest.main()
