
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
    # POST URN VALIDATION & HELPERS
    # --------------------------------

    VALID_POST_URN_PREFIXES = ("urn:li:share:", "urn:li:ugcPost:")

    def _validate_post_urn(self, post_urn: str) -> str:
        if not isinstance(post_urn, str) or not post_urn.strip():
            raise ValueError("post_urn must be a non-empty string")

        cleaned = post_urn.strip()

        for prefix in self.VALID_POST_URN_PREFIXES:
            if cleaned.startswith(prefix) and len(cleaned) > len(prefix):
                return cleaned

        raise ValueError(
            "Invalid LinkedIn post URN. Expected format: "
            "urn:li:share:<id> or urn:li:ugcPost:<id>"
        )

    def _format_http_error(self, response, action: str) -> str:
        status = response.status_code
        detail = (response.text or "").strip()

        if status == 401:
            return (
                f"LinkedIn authentication failed (401) while {action}. "
                f"Check LINKEDIN_ACCESS_TOKEN. Details: {detail}"
            )
        if status == 403:
            return (
                f"LinkedIn permission denied (403) while {action}. "
                "Your access token may not authorize this operation even if "
                f"w_member_social is enabled. Details: {detail}"
            )
        if status == 404:
            return (
                f"LinkedIn post not found (404) while {action}. "
                f"Verify the post URN. Details: {detail}"
            )

        return f"LinkedIn API Error ({status}) while {action}: {detail}"

    # --------------------------------
    # 6. EDIT POST (PARTIAL_UPDATE)
    # --------------------------------

    def edit_post(self, post_urn: str, new_text: str) -> dict:

        valid_urn = self._validate_post_urn(post_urn)

        if not isinstance(new_text, str) or not new_text.strip():
            raise ValueError("new_text cannot be empty")

        encoded_urn = quote(valid_urn, safe="")
        url = f"{self.BASE_URL}/rest/posts/{encoded_urn}"

        headers = {
            **self.json_headers,
            "X-RestLi-Method": "PARTIAL_UPDATE",
        }

        payload = {
            "patch": {
                "$set": {
                    "commentary": new_text.strip()
                }
            }
        }

        response = self.session.post(
            url,
            headers=headers,
            json=payload,
            timeout=30,
        )

        if not response.ok:
            raise RuntimeError(
                self._format_http_error(response, f"editing post {valid_urn}")
            )

        return {
            "success": True,
            "action": "edited",
            "post_urn": valid_urn,
            "status_code": response.status_code,
            "message": "LinkedIn post updated successfully",
        }

    # --------------------------------
    # 7. DELETE POST
    # --------------------------------

    def delete_post(self, post_urn: str) -> dict:

        valid_urn = self._validate_post_urn(post_urn)

        encoded_urn = quote(valid_urn, safe="")
        url = f"{self.BASE_URL}/rest/posts/{encoded_urn}"

        response = self.session.delete(
            url,
            headers=self.headers,
            timeout=30,
        )

        if not response.ok:
            return {
                "success": False,
                "action": "delete_failed",
                "post_urn": valid_urn,
                "status_code": response.status_code,
                "error": self._format_http_error(
                    response, f"deleting post {valid_urn}"
                ),
            }

        return {
            "success": True,
            "action": "deleted",
            "post_urn": valid_urn,
            "status_code": response.status_code,
            "message": "LinkedIn post deleted successfully",
        }
