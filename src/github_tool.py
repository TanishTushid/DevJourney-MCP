
import os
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



