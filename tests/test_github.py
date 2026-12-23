
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.github_tool import GitHubTool

github = GitHubTool()

# Test solution content
solution_code = '''\
class Solution:
    def containsDuplicate(self, nums: list[int]) -> bool:
        seen = set()

        for num in nums:
            if num in seen:
                return True
            seen.add(num)

        return False
'''

# Upload solution
result = github.upload_solution(
    topic="hashing",
    filename="test_contains_duplicate.py",
    content=solution_code,
    commit_message="Add Contains Duplicate solution"
)

print(result)
