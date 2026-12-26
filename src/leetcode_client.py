from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests

from src.leetcode_auth import LeetCodeAuth, LeetCodeAuthError

DEFAULT_TIMEZONE = "Asia/Kolkata"
IST_FALLBACK = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


def get_timezone(timezone_name: str = DEFAULT_TIMEZONE) -> tzinfo:
    try:
        return ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        if timezone_name == "Asia/Kolkata":
            return IST_FALLBACK
        raise


class LeetCodeClientError(RuntimeError):
    """Base error for LeetCode GraphQL client failures."""


class LeetCodeRateLimitError(LeetCodeClientError):
    """Raised when LeetCode rate-limits requests."""


class LeetCodeClient:
    """Read-only GraphQL client for LeetCode profile, submissions, and problem metadata."""

    GRAPHQL_URL = "https://leetcode.com/graphql"
    DEFAULT_TIMEOUT = 20

    _USER_PROFILE_QUERY = """
    query userPublicProfile($username: String!) {
      matchedUser(username: $username) {
        username
        profile {
          realName
          ranking
          userAvatar
          aboutMe
        }
        submitStats: submitStatsGlobal {
          acSubmissionNum {
            difficulty
            count
            submissions
          }
        }
      }
    }
    """

    _RECENT_SUBMISSIONS_QUERY = """
    query recentSubmissions($username: String!, $limit: Int!) {
      recentSubmissionList(username: $username, limit: $limit) {
        id
        title
        titleSlug
        timestamp
        statusDisplay
        lang
      }
    }
    """

    _SUBMISSION_LIST_QUERY = """
    query submissionList($offset: Int!, $limit: Int!, $questionSlug: String) {
      submissionList(offset: $offset, limit: $limit, questionSlug: $questionSlug) {
        hasNext
        submissions {
          id
          title
          titleSlug
          statusDisplay
          lang
          timestamp
          runtime
          memory
        }
      }
    }
    """

    _SUBMISSION_DETAILS_QUERY = """
    query submissionDetails($submissionId: Int!) {
      submissionDetails(submissionId: $submissionId) {
        runtime
        runtimeDisplay
        memory
        memoryDisplay
        code
        timestamp
        statusCode
        lang {
          name
          verboseName
        }
        question {
          questionId
          questionFrontendId
          title
          titleSlug
          difficulty
          topicTags {
            name
            slug
          }
        }
      }
    }
    """

    _QUESTION_DATA_QUERY = """
    query questionData($titleSlug: String!) {
      question(titleSlug: $titleSlug) {
        questionId
        questionFrontendId
        title
        titleSlug
        difficulty
        topicTags {
          name
          slug
        }
      }
    }
    """

    def __init__(
        self,
        auth: LeetCodeAuth | None = None,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        self.auth = auth or LeetCodeAuth()
        self.timeout = timeout
        self.session: requests.Session = self.auth.build_session()

    def _execute_query(
        self,
        query: str,
        variables: dict[str, Any],
        operation_name: str,
        require_auth: bool = False,
    ) -> dict[str, Any]:
        if require_auth:
            self.auth.require_authenticated()

        try:
            response = self.session.post(
                self.GRAPHQL_URL,
                json={"query": query, "variables": variables},
                timeout=self.timeout,
            )
        except requests.Timeout as exc:
            raise LeetCodeClientError(
                f"LeetCode request timed out during {operation_name}"
            ) from exc
        except requests.RequestException as exc:
            raise LeetCodeClientError(
                f"Network error calling LeetCode during {operation_name}: {exc}"
            ) from exc

        if response.status_code == 429:
            raise LeetCodeRateLimitError(
                f"LeetCode rate limit exceeded (429) during {operation_name}. Retry later."
            )

        if response.status_code in (401, 403):
            raise LeetCodeAuthError(
                f"LeetCode rejected credentials ({response.status_code}) during {operation_name}. "
                "Your LEETCODE_SESSION or LEETCODE_CSRF_TOKEN may be expired."
            )

        if not response.ok:
            raise LeetCodeClientError(
                f"LeetCode HTTP {response.status_code} during {operation_name}: "
                f"{(response.text or '')[:300]}"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise LeetCodeClientError(
                f"LeetCode returned non-JSON response during {operation_name}"
            ) from exc

        if payload.get("errors"):
            messages = "; ".join(
                str(err.get("message", err)) for err in payload["errors"]
            )
            lowered = messages.lower()
            if "not authenticated" in lowered or "login" in lowered or "permission" in lowered:
                raise LeetCodeAuthError(
                    f"LeetCode authentication error during {operation_name}: {messages}"
                )
            raise LeetCodeClientError(
                f"LeetCode GraphQL error during {operation_name}: {messages}"
            )

        return payload.get("data") or {}

    def get_user_profile(self, username: str | None = None) -> dict[str, Any]:
        target = (username or self.auth.username).strip()
        if not target:
            raise ValueError("username must be a non-empty string")

        data = self._execute_query(
            self._USER_PROFILE_QUERY,
            {"username": target},
            "get_user_profile",
            require_auth=False,
        )
        matched = data.get("matchedUser")
        if not matched:
            raise LeetCodeClientError(f"LeetCode user not found: {target}")
        return matched

    def get_recent_submissions(
        self,
        username: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        target = (username or self.auth.username).strip()
        if not target:
            raise ValueError("username must be a non-empty string")
        if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 50):
            raise ValueError("limit must be an integer between 1 and 50")

        data = self._execute_query(
            self._RECENT_SUBMISSIONS_QUERY,
            {"username": target, "limit": limit},
            "get_recent_submissions",
            require_auth=False,
        )
        return data.get("recentSubmissionList") or []

    def get_submissions_page(
        self,
        offset: int = 0,
        limit: int = 20,
        question_slug: str | None = None,
    ) -> dict[str, Any]:
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError("offset must be a non-negative integer")
        if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 50):
            raise ValueError("limit must be an integer between 1 and 50")

        data = self._execute_query(
            self._SUBMISSION_LIST_QUERY,
            {"offset": offset, "limit": limit, "questionSlug": question_slug},
            "get_submissions_page",
            require_auth=True,
        )
        result = data.get("submissionList")
        if result is None:
            raise LeetCodeAuthError(
                "LeetCode returned empty submissionList; LEETCODE_SESSION may be expired."
            )
        return {
            "has_next": bool(result.get("hasNext")),
            "submissions": result.get("submissions") or [],
        }

    def get_submissions_for_date(
        self,
        target_date: date | None = None,
        timezone_name: str = DEFAULT_TIMEZONE,
        page_size: int = 20,
        max_pages: int = 10,
    ) -> list[dict[str, Any]]:
        tz = get_timezone(timezone_name)
        day = target_date or datetime.now(tz).date()
        collected: list[dict[str, Any]] = []

        if self.auth.is_authenticated:
            offset = 0
            for _ in range(max_pages):
                page = self.get_submissions_page(offset=offset, limit=page_size)
                items = page["submissions"]
                if not items:
                    break

                reached_older_day = False
                for item in items:
                    ts = int(item["timestamp"])
                    sub_date = datetime.fromtimestamp(ts, tz=tz).date()
                    if sub_date == day:
                        collected.append(item)
                    elif sub_date < day:
                        reached_older_day = True

                if reached_older_day or not page["has_next"]:
                    break
                offset += page_size
            return collected

        # Fallback to public recentSubmissionList when no session cookie is configured
        recent = self.get_recent_submissions(limit=20)
        for item in recent:
            ts = int(item["timestamp"])
            if datetime.fromtimestamp(ts, tz=tz).date() == day:
                collected.append(item)
        return collected

    def get_submission_details(self, submission_id: int) -> dict[str, Any]:
        if isinstance(submission_id, bool) or not isinstance(submission_id, int) or submission_id <= 0:
            raise ValueError("submission_id must be a positive integer")

        data = self._execute_query(
            self._SUBMISSION_DETAILS_QUERY,
            {"submissionId": submission_id},
            f"get_submission_details({submission_id})",
            require_auth=True,
        )
        details = data.get("submissionDetails")
        if not details:
            raise LeetCodeAuthError(
                f"Unable to retrieve details for submission {submission_id}. "
                "Your LEETCODE_SESSION may be expired or the submission does not belong to your account."
            )
        return details

    def get_question_data(self, title_slug: str) -> dict[str, Any]:
        if not isinstance(title_slug, str) or not title_slug.strip():
            raise ValueError("title_slug must be a non-empty string")

        slug = title_slug.strip().lower()
        data = self._execute_query(
            self._QUESTION_DATA_QUERY,
            {"titleSlug": slug},
            f"get_question_data({slug})",
            require_auth=False,
        )
        question = data.get("question")
        if not question:
            raise LeetCodeClientError(f"LeetCode problem not found: {slug}")
        return question
