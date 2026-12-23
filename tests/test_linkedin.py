
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.linkedin_tool import LinkedInTool


IMAGE_PATH = BASE_DIR / "assets" / "leetcode.png"


linkedin = LinkedInTool()


post_text = """
🚀 Another LeetCode problem solved!

Improving my problem-solving skills one problem at a time.

Consistency is the key to growth.

#Python #DSA #LeetCode #CodingJourney
"""


try:

    print("Publishing LinkedIn post...")

    result = linkedin.publish_image_post(
        text=post_text,
        image_path=IMAGE_PATH,
    )

    print("\nPost published successfully!")

    print("Image URN:", result["image"]["image_urn"])
    print("Post ID:", result["post"]["post_id"])

except Exception as error:

    print("\nError:", error)
