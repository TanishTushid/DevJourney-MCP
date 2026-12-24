
import os
import re
import base64
from pathlib import Path
from urllib.parse import quote
import requests

from dotenv import load_dotenv


ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)


class GitHubTool:

    def __init__(self):

        self.token = os.getenv("GITHUB_TOKEN")
        self.owner = os.getenv("GITHUB_USERNAME")
        self.repo = os.getenv("GITHUB_REPO")
        self.branch = os.getenv("GITHUB_BRANCH", "main")

        if not all([self.token, self.owner, self.repo]):
            raise ValueError("Missing GitHub credentials in .env")

        self.base_url = (
            f"https://api.github.com/repos/{self.owner}/{self.repo}"
        )

        self.headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": "2022-11-28"
        }

        # Existing folders in your repository
        self.topic_folders = {
            "hashing": "Hashing",
            "linked_list": "Linked_List",
            "queue": "Queue",
            "recursion": "Recursion",
            "searching": "Searching",
            "sliding_window": "Sliding_window",
            "two_pointers": "Two_Pointers",
            "matrix": "matrix",
            "sorting": "sorting",
            "stack": "stack"
        }

    # -----------------------------------------
    # 1. Repository Information
    # -----------------------------------------

    def get_repo_info(self):

        response = requests.get(
            self.base_url,
            headers=self.headers,
            timeout=15
        )

        response.raise_for_status()

        return response.json()

    # -----------------------------------------
    # 2. Get Repository Structure
    # -----------------------------------------

    def get_repo_structure(self):

        response = requests.get(
            f"{self.base_url}/contents",
            headers=self.headers,
            params={"ref": self.branch},
            timeout=15
        )

        response.raise_for_status()

        contents = response.json()

        structure = {
            "folders": [],
            "files": []
        }

        for item in contents:

            if item["type"] == "dir":
                structure["folders"].append(item["name"])

            elif item["type"] == "file":
                structure["files"].append(item["name"])

        return structure

    # -----------------------------------------
    # 3. Get Existing File SHA
    # -----------------------------------------

    def _get_file_sha(self, file_path):

        encoded_path = quote(file_path, safe="/")
        response = requests.get(
            f"{self.base_url}/contents/{encoded_path}",
            headers=self.headers,
            params={"ref": self.branch},
            timeout=15
        )

        if response.status_code == 404:
            return None

        response.raise_for_status()

        return response.json()["sha"]

    # -----------------------------------------
    # 4. Upload LeetCode Solution
    # -----------------------------------------

    def upload_solution(
        self,
        topic,
        filename,
        content,
        commit_message=None
    ):

        if not isinstance(topic, str):
            raise ValueError("Topic must be a string")

        normalized_topic = topic.strip().lower()

        if normalized_topic not in self.topic_folders:
            raise ValueError(f"Unknown topic: {topic}")

        if not filename or filename in {".", ".."}:
            raise ValueError("Invalid filename")

        if "/" in filename or "\\" in filename or filename != os.path.basename(filename):
            raise ValueError("Filename must not contain directory paths")

        if not filename.endswith(".py"):
            raise ValueError("Only Python solution files are supported")

        if not isinstance(content, str):
            raise TypeError("Solution content must be a string")

        folder = self.topic_folders[normalized_topic]

        file_path = f"{folder}/{filename}"
        encoded_path = quote(file_path, safe="/")

        # Check whether file already exists
        sha = self._get_file_sha(file_path)

        encoded_content = base64.b64encode(
            content.encode("utf-8")
        ).decode("utf-8")

        if commit_message is None:
            action = "Update" if sha else "Add"
            commit_message = f"{action} {filename}"

        payload = {
            "message": commit_message,
            "content": encoded_content,
            "branch": self.branch
        }

        # GitHub requires SHA when updating an existing file
        if sha:
            payload["sha"] = sha

        response = requests.put(
            f"{self.base_url}/contents/{encoded_path}",
            headers=self.headers,
            json=payload,
            timeout=30
        )

        response.raise_for_status()

        result = response.json()

        return {
            "success": True,
            "action": "updated" if sha else "created",
            "file_path": file_path,
            "commit_sha": result["commit"]["sha"],
            "url": result["content"]["html_url"]
        }

    # -----------------------------------------
    # 5. Check Whether a Solution Exists
    # -----------------------------------------

    _KNOWN_EXTENSIONS = {
        ".py", ".cpp", ".cc", ".c", ".java",
        ".js", ".ts", ".go", ".rs", ".md", ".txt",
    }

    @staticmethod
    def _normalize_key(value: str) -> str:
        return re.sub(r"[\s-]+", "_", value.strip().lower()).strip("_")

    def _resolve_topic_folder(self, topic: str) -> str:
        if not isinstance(topic, str) or not topic.strip():
            raise ValueError("Topic must be a non-empty string")

        cleaned = topic.strip().strip("/\\")
        if not cleaned:
            raise ValueError("Topic must be a non-empty string")

        key = self._normalize_key(cleaned)
        if key in self.topic_folders:
            return self.topic_folders[key]

        for folder in self.topic_folders.values():
            if self._normalize_key(folder) == key:
                return folder

        return cleaned

    def _normalize_problem_slug(self, problem_slug: str) -> str:
        if not isinstance(problem_slug, str):
            raise ValueError("problem_slug must be a non-empty string")

        slug = problem_slug.strip().strip("/\\").lower()
        if not slug:
            raise ValueError("problem_slug must be a non-empty string")

        suffix = Path(slug).suffix
        if suffix in self._KNOWN_EXTENSIONS and len(slug) > len(suffix):
            slug = slug[: -len(suffix)]

        return slug

    def _raise_for_github_error(self, response: requests.Response, context: str) -> None:
        status = response.status_code

        try:
            detail = response.json().get("message", response.text)
        except ValueError:
            detail = response.text

        if status == 401:
            raise PermissionError(
                f"GitHub authentication failed (401) while {context}: {detail}"
            )

        if status in (403, 429):
            remaining = response.headers.get("X-RateLimit-Remaining")
            reset = response.headers.get("X-RateLimit-Reset")
            is_rate_limit = (
                status == 429
                or remaining == "0"
                or "rate limit" in str(detail).lower()
            )
            if is_rate_limit:
                reset_info = f" (resets at epoch {reset})" if reset else ""
                raise RuntimeError(
                    f"GitHub API rate limit exceeded ({status}) while {context}"
                    f"{reset_info}: {detail}"
                )
            raise RuntimeError(
                f"GitHub access denied (403) while {context}: {detail}"
            )

        response.raise_for_status()

    def solution_exists(self, topic: str, problem_slug: str) -> dict:
        folder = self._resolve_topic_folder(topic)
        slug = self._normalize_problem_slug(problem_slug)
        slug_key = self._normalize_key(slug)

        encoded_folder = quote(folder, safe="/")
        response = requests.get(
            f"{self.base_url}/contents/{encoded_folder}",
            headers=self.headers,
            params={"ref": self.branch},
            timeout=15,
        )

        if response.status_code == 404:
            return {
                "exists": False,
                "topic": folder,
                "problem_slug": slug,
                "matches": [],
                "branch": self.branch,
            }

        if not response.ok:
            self._raise_for_github_error(
                response,
                f"checking topic folder '{folder}' on branch '{self.branch}'",
            )

        contents = response.json()
        if not isinstance(contents, list):
            contents = [contents]

        matches = []
        for item in contents:
            item_name = item.get("name", "")
            item_path = item.get("path", f"{folder}/{item_name}")
            item_type = item.get("type")

            if item_type == "dir":
                candidate_key = self._normalize_key(item_name)
                if candidate_key == slug_key:
                    matches.append(item_path)
            else:
                stem = item_name
                suffix = Path(item_name).suffix.lower()
                if suffix in self._KNOWN_EXTENSIONS and len(item_name) > len(suffix):
                    stem = item_name[: -len(suffix)]
                if self._normalize_key(stem) == slug_key:
                    matches.append(item_path)

        matches.sort()

        return {
            "exists": bool(matches),
            "topic": folder,
            "problem_slug": slug,
            "matches": matches,
            "branch": self.branch,
        }


# -----------------------------------------
# Testing
# -----------------------------------------

if __name__ == "__main__":

    github = GitHubTool()

    # Test repository connection
    repo = github.get_repo_info()

    print("Repository:", repo["full_name"])
    print("Default branch:", repo["default_branch"])

    # Test repository structure
    structure = github.get_repo_structure()

    print("\nFolders:")

    for folder in structure["folders"]:
        print("-", folder)

    print("\nFiles:")

    for file in structure["files"]:
        print("-", file)



