import os
from pathlib import Path

import requests
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)


class LeetCodeAuthError(RuntimeError):
    """Raised when LeetCode authentication is missing or expired."""


class LeetCodeAuth:
    """Manages LeetCode credentials and authenticated HTTP session construction."""

    LEETCODE_BASE_URL = "https://leetcode.com"
    DEFAULT_USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )

    def __init__(
        self,
        username: str | None = None,
        session_cookie: str | None = None,
        csrf_token: str | None = None,
    ) -> None:
        self.username = (
            username if username is not None else os.getenv("LEETCODE_USERNAME", "")
        ).strip()
        self._session_cookie = (
            session_cookie
            if session_cookie is not None
            else os.getenv("LEETCODE_SESSION", "")
        ).strip()
        self._csrf_token = (
            csrf_token
            if csrf_token is not None
            else os.getenv("LEETCODE_CSRF_TOKEN", "")
        ).strip()

        if not self.username:
            raise ValueError("LEETCODE_USERNAME is missing in environment")

    @property
    def is_authenticated(self) -> bool:
        return bool(self._session_cookie and self._csrf_token)

    def require_authenticated(self) -> None:
        if not self._session_cookie:
            raise LeetCodeAuthError(
                "LEETCODE_SESSION is missing. Set it in .env to access private submission details."
            )
        if not self._csrf_token:
            raise LeetCodeAuthError(
                "LEETCODE_CSRF_TOKEN is missing. Set it in .env to access private submission details."
            )

    def build_session(self) -> requests.Session:
        session = requests.Session()
        headers = {
            "Content-Type": "application/json",
            "Referer": self.LEETCODE_BASE_URL,
            "Origin": self.LEETCODE_BASE_URL,
            "User-Agent": self.DEFAULT_USER_AGENT,
        }
        if self._session_cookie:
            session.cookies.set(
                "LEETCODE_SESSION", self._session_cookie, domain="leetcode.com"
            )
        if self._csrf_token:
            session.cookies.set(
                "csrftoken", self._csrf_token, domain="leetcode.com"
            )
            headers["x-csrftoken"] = self._csrf_token

        session.headers.update(headers)
        return session

    def __repr__(self) -> str:
        return (
            f"LeetCodeAuth(username={self.username!r}, "
            f"authenticated={self.is_authenticated})"
        )
