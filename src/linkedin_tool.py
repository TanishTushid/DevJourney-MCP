import mimetypes
import os
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)


class LinkedInTool:
    BASE_URL = "https://api.linkedin.com"
    VALID_POST_URN_PREFIXES = ("urn:li:share:", "urn:li:ugcPost:")
    SUPPORTED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/gif"}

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

    def _handle_response(self, response, action: str = "calling LinkedIn API"):
        if not response.ok:
            raise RuntimeError(self._format_http_error(response, action))
        return response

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
                f"LinkedIn resource not found (404) while {action}. "
                f"Verify the URN or endpoint. Details: {detail}"
            )
        return f"LinkedIn API Error ({status}) while {action}: {detail}"

    def _normalize_optional_path(self, image_path) -> Path | None:
        if image_path is None:
            return None
        if isinstance(image_path, Path):
            return image_path.expanduser().resolve()
        if isinstance(image_path, str):
            cleaned = image_path.strip()
            if not cleaned:
                raise ValueError("image_path cannot be an empty string")
            return Path(cleaned).expanduser().resolve()
        raise ValueError("image_path must be a file path string or Path")

    def _normalize_optional_image_urn(self, image_urn) -> str | None:
        if image_urn is None:
            return None
        if not isinstance(image_urn, str) or not image_urn.strip():
            raise ValueError("image_urn must be a non-empty string")
        cleaned = image_urn.strip()
        if not cleaned.startswith("urn:li:image:"):
            raise ValueError("Invalid LinkedIn image URN")
        return cleaned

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

    # --------------------------------
    # 1. GET LINKEDIN PROFILE
    # --------------------------------

    def get_profile(self):
        response = self.session.get(
            f"{self.BASE_URL}/v2/userinfo",
            headers={"Authorization": f"Bearer {self.access_token}"},
            timeout=30,
        )

        if response.status_code == 403:
            raise RuntimeError(
                "LinkedIn profile access denied. "
                "Check OAuth scopes: openid and profile."
            )

        self._handle_response(response, "fetching LinkedIn profile")
        profile = response.json()

        person_id = profile.get("sub")
        if not person_id:
            raise RuntimeError("LinkedIn did not return the member ID (sub)")

        self.person_id = person_id

        return {
            "name": profile.get("name"),
            "person_id": self.person_id,
            "author_urn": f"urn:li:person:{self.person_id}",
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
        resolved_path = self._normalize_optional_path(image_path)
        if resolved_path is None or not resolved_path.is_file():
            raise FileNotFoundError(f"Image not found: {resolved_path}")

        content_type, _ = mimetypes.guess_type(resolved_path.name)
        if content_type not in self.SUPPORTED_IMAGE_TYPES:
            raise ValueError("Only JPG, JPEG, PNG and GIF images are supported")

        author_urn = self.get_member_urn()

        initialize_url = f"{self.BASE_URL}/rest/images?action=initializeUpload"
        payload = {"initializeUploadRequest": {"owner": author_urn}}

        response = self.session.post(
            initialize_url,
            headers=self.json_headers,
            json=payload,
            timeout=30,
        )
        self._handle_response(response, "initializing LinkedIn image upload")

        upload_data = response.json().get("value", {})
        upload_url = upload_data.get("uploadUrl")
        image_urn = upload_data.get("image")

        if not upload_url or not image_urn:
            raise RuntimeError("LinkedIn did not return uploadUrl or image URN")

        image_bytes = resolved_path.read_bytes()
        upload_response = self.session.put(
            upload_url,
            data=image_bytes,
            headers={"Content-Type": content_type},
            timeout=120,
        )
        self._handle_response(upload_response, "uploading image binary to LinkedIn")

        return {
            "success": True,
            "image_urn": image_urn,
            "upload_status": upload_response.status_code,
            "message": "Image uploaded successfully",
        }

    # --------------------------------
    # 4. CREATE POST (TEXT OR IMAGE)
    # --------------------------------

    def create_post(
        self,
        text,
        image_urn=None,
        alt_text="Attached image",
        title=None,
    ):
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Post text cannot be empty")

        valid_image_urn = self._normalize_optional_image_urn(image_urn)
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

        if valid_image_urn:
            media_payload = {
                "id": valid_image_urn,
                "altText": (alt_text or "Attached image").strip(),
            }
            if title and title.strip():
                media_payload["title"] = title.strip()
            payload["content"] = {"media": media_payload}

        response = self.session.post(
            post_url,
            headers=self.json_headers,
            json=payload,
            timeout=30,
        )
        self._handle_response(response, "creating LinkedIn post")

        post_id = (
            response.headers.get("x-restli-id")
            or response.headers.get("X-RestLi-Id")
        )

        return {
            "success": True,
            "post_id": post_id,
            "has_image": bool(valid_image_urn),
            "message": "LinkedIn post published successfully",
        }

    # --------------------------------
    # 5. PUBLISH POST (OPTIONAL IMAGE)
    # --------------------------------

    def publish_image_post(
        self,
        text,
        image_path=None,
        alt_text="Attached image",
        title=None,
    ):
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Post text cannot be empty")

        resolved_path = self._normalize_optional_path(image_path)

        image_result = None
        image_urn = None

        if resolved_path is not None:
            image_result = self.upload_image(resolved_path)
            image_urn = image_result["image_urn"]

        post_result = self.create_post(
            text=text,
            image_urn=image_urn,
            alt_text=alt_text,
            title=title,
        )

        return {
            "success": True,
            "image": image_result,
            "post": post_result,
            "message": (
                "Image post published successfully"
                if resolved_path is not None
                else "Text post published successfully"
            ),
        }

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
        payload = {"patch": {"$set": {"commentary": new_text.strip()}}}

        response = self.session.post(
            url,
            headers=headers,
            json=payload,
            timeout=30,
        )
        self._handle_response(response, f"editing post {valid_urn}")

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
                "error": self._format_http_error(response, f"deleting post {valid_urn}"),
            }

        return {
            "success": True,
            "action": "deleted",
            "post_urn": valid_urn,
            "status_code": response.status_code,
            "message": "LinkedIn post deleted successfully",
        }
