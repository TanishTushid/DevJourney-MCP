
import os
import mimetypes
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import load_dotenv


ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)


class LinkedInTool:

    BASE_URL = "https://api.linkedin.com"

    def __init__(self):

        self.access_token = os.getenv("LINKEDIN_ACCESS_TOKEN")
        self.api_version = os.getenv("LINKEDIN_VERSION")

        if not self.access_token:
            raise ValueError("LINKEDIN_ACCESS_TOKEN is missing")

        if not self.api_version:
            raise ValueError("LINKEDIN_VERSION is missing")

        self.person_id = None

        self.headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Linkedin-Version": self.api_version,
            "X-Restli-Protocol-Version": "2.0.0",
        }

        self.json_headers = {
            **self.headers,
            "Content-Type": "application/json",
        }

        self.session = requests.Session()

    # --------------------------------
    # COMMON RESPONSE HANDLER
    # --------------------------------

    def _handle_response(self, response):

        if not response.ok:
            raise RuntimeError(
                f"LinkedIn API Error: {response.status_code} - "
                f"{response.text}"
            )

        return response

    # --------------------------------
    # 1. GET LINKEDIN PROFILE
    # --------------------------------

    def get_profile(self):

        response = self.session.get(
            f"{self.BASE_URL}/v2/userinfo",
            headers={
                "Authorization": f"Bearer {self.access_token}"
            },
            timeout=30,
        )

        if response.status_code == 403:
            raise RuntimeError(
                "LinkedIn profile access denied. "
                "Check OAuth scopes: openid and profile."
            )

        self._handle_response(response)

        profile = response.json()

        self.person_id = profile.get("sub")

        if not self.person_id:
            raise RuntimeError(
                "LinkedIn did not return the member ID (sub)"
            )

        return {
            "name": profile.get("name"),
            "person_id": self.person_id,
            "author_urn": self.get_member_urn(),
        }

    # --------------------------------
    # 2. GET MEMBER URN
    # --------------------------------

    def get_member_urn(self):

        if not self.person_id:
            self.get_profile()

        return f"urn:li:person:{self.person_id}"

    # --------------------------------
    # 3. UPLOAD IMAGE
    # --------------------------------

    def upload_image(self, image_path):

        image_path = Path(image_path)

        if not image_path.is_file():
            raise FileNotFoundError(
                f"Image not found: {image_path}"
            )

        content_type, _ = mimetypes.guess_type(image_path.name)

        supported_types = {
            "image/jpeg",
            "image/png",
            "image/gif",
        }

        if content_type not in supported_types:
            raise ValueError(
                "Only JPG, JPEG, PNG and GIF images are supported"
            )

        author_urn = self.get_member_urn()

        # Step 1: Initialize image upload

        initialize_url = (
            f"{self.BASE_URL}/rest/images?action=initializeUpload"
        )

        payload = {
            "initializeUploadRequest": {
                "owner": author_urn
            }
        }

        response = self.session.post(
            initialize_url,
            headers=self.json_headers,
            json=payload,
            timeout=30,
        )

        self._handle_response(response)

        upload_data = response.json().get("value", {})

        upload_url = upload_data.get("uploadUrl")
        image_urn = upload_data.get("image")

        if not upload_url or not image_urn:
            raise RuntimeError(
                "LinkedIn did not return uploadUrl or image URN"
            )

        # Step 2: Upload image binary

        with image_path.open("rb") as image_file:

            upload_response = self.session.put(
                upload_url,
                data=image_file,
                headers={
                    "Content-Type": content_type
                },
                timeout=120,
            )

        self._handle_response(upload_response)

        return {
            "success": True,
            "image_urn": image_urn,
            "message": "Image uploaded successfully",
        }

    # --------------------------------
    # 4. CREATE POST (TEXT OR IMAGE)
    # --------------------------------

    def create_post(self, text, image_urn=None):

        if not text or not text.strip():
            raise ValueError("Post text cannot be empty")

        has_image = image_urn is not None and (
            not isinstance(image_urn, str) or bool(image_urn.strip())
        )

        if has_image:
            if not isinstance(image_urn, str) or not image_urn.startswith("urn:li:image:"):
                raise ValueError("Invalid LinkedIn image URN")

        author_urn = self.get_member_urn()

        post_url = f"{self.BASE_URL}/rest/posts"

        payload = {
            "author": author_urn,
            "commentary": text.strip(),
            "visibility": "PUBLIC",
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        }

        if has_image:
            payload["content"] = {
                "media": {
                    "id": image_urn.strip(),
                    "title": "LeetCode Accepted Submission",
                }
            }

        response = self.session.post(
            post_url,
            headers=self.json_headers,
            json=payload,
            timeout=30,
        )

        self._handle_response(response)

        post_id = (
            response.headers.get("x-restli-id")
            or response.headers.get("X-RestLi-Id")
        )

        return {
            "success": True,
            "post_id": post_id,
            "has_image": has_image,
            "message": "LinkedIn post published successfully",
        }

    # --------------------------------
    # 5. PUBLISH POST (OPTIONAL IMAGE)
    # --------------------------------

    def publish_image_post(self, text, image_path=None):

        if not text or not text.strip():
            raise ValueError("Post text cannot be empty")

        # Step 1: Fetch profile if required

        if not self.person_id:
            self.get_profile()

        # Step 2: Upload image if provided

        has_image = image_path is not None and (
            not isinstance(image_path, str) or bool(image_path.strip())
        )

        image_result = None
        image_urn = None

        if has_image:
            image_result = self.upload_image(image_path)
            image_urn = image_result["image_urn"]

        # Step 3: Publish post

        post_result = self.create_post(
            text=text,
            image_urn=image_urn,
        )

        return {
            "success": True,
            "image": image_result,
            "post": post_result,
            "message": (
                "Image post published successfully"
                if has_image
                else "Text post published successfully"
            ),
        }

    # --------------------------------
    # 6. GET RECENT POSTS
    # --------------------------------

    def get_recent_linkedin_posts(self, limit: int = 5):

        if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 100):
            raise ValueError("limit must be an integer between 1 and 100")

        author_urn = self.get_member_urn()
        encoded_author = quote(author_urn, safe="")

        url = (
            f"{self.BASE_URL}/rest/posts"
            f"?q=author&author={encoded_author}&count={limit}&sortBy=CREATED"
        )

        response = self.session.get(
            url,
            headers=self.headers,
            timeout=30,
        )

        if response.status_code == 403:
            raise RuntimeError(
                "LinkedIn posts access denied. "
                "Reading member posts requires the restricted r_member_social scope."
            )

        self._handle_response(response)

        data = response.json()
        elements = data.get("elements", [])

        posts = [
            {
                "id": post.get("id"),
                "commentary": post.get("commentary"),
                "created_at": post.get("createdAt"),
                "last_modified_at": post.get("lastModifiedAt"),
                "visibility": post.get("visibility"),
                "lifecycle_state": post.get("lifecycleState"),
                "has_media": bool(post.get("content", {}).get("media")),
            }
            for post in elements
        ]

        return {
            "author_urn": author_urn,
            "count": len(posts),
            "posts": posts,
        }
