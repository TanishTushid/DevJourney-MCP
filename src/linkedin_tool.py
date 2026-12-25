<<<<<<< HEAD
import logging
=======

import os
import re
>>>>>>> 356ee57 (Update project code)
import mimetypes
import os
import sys
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

logger = logging.getLogger("devjourney-mcp")
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stderr)
    _handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)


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

<<<<<<< HEAD
=======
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
            "commentary": self._escape_little_text(text.strip()),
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
    _LITTLE_TEXT_RESERVED_RE = re.compile(r"([\\|{}@\[\]()<>#*_~])")

    @classmethod
    def _escape_little_text(cls, text: str) -> str:
        """Escape LinkedIn Little Text reserved characters so commentary is not truncated."""
        return cls._LITTLE_TEXT_RESERVED_RE.sub(r"\\\1", text)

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

>>>>>>> 356ee57 (Update project code)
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

    def _normalize_commentary(self, text: str) -> str:
        if not isinstance(text, str):
            raise ValueError("Post text must be a string")
        cleaned = text.replace("\r\n", "\n").strip()
        if not cleaned:
            raise ValueError("Post text cannot be empty")
        # Unescape literal \n only when an MCP client sent a single-line escaped string
        if "\n" not in cleaned and "\\n" in cleaned:
            cleaned = cleaned.replace("\\r\\n", "\n").replace("\\n", "\n")
        return cleaned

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
        commentary = self._normalize_commentary(text)
        valid_image_urn = self._normalize_optional_image_urn(image_urn)
        author_urn = self.get_member_urn()

        post_url = f"{self.BASE_URL}/rest/posts"
        payload = {
            "author": author_urn,
            "commentary": commentary,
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

        logger.info(
            "LINKEDIN_CREATE_REQ commentary_len=%d lines=%d has_image=%s first_line=%r",
            len(commentary),
            len(commentary.splitlines()),
            bool(valid_image_urn),
            commentary.splitlines()[0],
        )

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
        logger.info(
            "LINKEDIN_CREATE_RES status=%s post_id=%s body=%s",
            response.status_code,
            post_id,
            (response.text or "")[:300],
        )

        return {
            "success": True,
            "post_id": post_id,
            "commentary_len": len(commentary),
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
        commentary = self._normalize_commentary(text)
        resolved_path = self._normalize_optional_path(image_path)

        image_result = None
        image_urn = None

        if resolved_path is not None:
            image_result = self.upload_image(resolved_path)
            image_urn = image_result["image_urn"]

        post_result = self.create_post(
            text=commentary,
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
    # 6. GET POST (VERIFY STORED TEXT)
    # --------------------------------

    def get_post(self, post_urn: str) -> dict:
        valid_urn = self._validate_post_urn(post_urn)
        encoded_urn = quote(valid_urn, safe="")
        url = f"{self.BASE_URL}/rest/posts/{encoded_urn}"

        response = self.session.get(url, headers=self.headers, timeout=30)
        self._handle_response(response, f"fetching post {valid_urn}")

        data = response.json()
        commentary = data.get("commentary", "")
        return {
            "post_urn": valid_urn,
            "commentary_len": len(commentary),
            "commentary": commentary,
            "lifecycleState": data.get("lifecycleState"),
        }

    # --------------------------------
    # 7. EDIT POST (PARTIAL_UPDATE)
    # --------------------------------

    def edit_post(self, post_urn: str, new_text: str) -> dict:
        valid_urn = self._validate_post_urn(post_urn)
        commentary = self._normalize_commentary(new_text)

        encoded_urn = quote(valid_urn, safe="")
        url = f"{self.BASE_URL}/rest/posts/{encoded_urn}"

        headers = {
            **self.json_headers,
            "X-RestLi-Method": "PARTIAL_UPDATE",
        }
        payload = {"patch": {"$set": {"commentary": commentary}}}

<<<<<<< HEAD
        logger.info(
            "LINKEDIN_EDIT_REQ post_urn=%s commentary_len=%d",
            valid_urn,
            len(commentary),
        )
=======
        payload = {
            "patch": {
                "$set": {
                    "commentary": self._escape_little_text(new_text.strip())
                }
            }
        }
>>>>>>> 356ee57 (Update project code)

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
            "commentary_len": len(commentary),
            "status_code": response.status_code,
            "message": "LinkedIn post updated successfully",
        }

    # --------------------------------
    # 8. DELETE POST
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
