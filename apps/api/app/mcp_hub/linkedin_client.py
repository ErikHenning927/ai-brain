"""Async Official LinkedIn API v2 / OpenID Client (adapted from surucucu-app)."""

import urllib.parse
from typing import Any

import httpx

LINKEDIN_API_BASE = "https://api.linkedin.com"
LINKEDIN_REST_VERSION = "202401"


class LinkedInClient:
    """Async client for LinkedIn OpenID UserInfo, ugcPosts, and Social Actions."""

    def __init__(
        self,
        access_token: str = "",
        person_urn: str = "",
        timeout: float = 12.0,
    ) -> None:
        self.access_token = (access_token or "").strip()
        self.person_urn = (person_urn or "").strip()
        self.timeout = timeout

    @property
    def is_configured(self) -> bool:
        return bool(self.access_token)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": LINKEDIN_REST_VERSION,
        }

    async def get_profile(self) -> dict[str, Any]:
        """Reads authenticated profile metadata via OpenID /v2/userinfo."""
        if not self.is_configured:
            return {"connected": False, "reason": "Access token do LinkedIn não configurado."}

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(
                    f"{LINKEDIN_API_BASE}/v2/userinfo",
                    headers={"Authorization": f"Bearer {self.access_token}"},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    name = data.get("name") or f"{data.get('given_name', '')} {data.get('family_name', '')}".strip()
                    sub = data.get("sub")
                    urn = f"urn:li:person:{sub}" if sub and not str(sub).startswith("urn:") else sub
                    return {
                        "connected": True,
                        "name": name,
                        "given_name": data.get("given_name"),
                        "family_name": data.get("family_name"),
                        "member_id": sub,
                        "person_urn": urn or self.person_urn,
                        "picture": data.get("picture"),
                        "locale": data.get("locale"),
                        "email": data.get("email"),
                    }
                return {
                    "connected": False,
                    "status_code": resp.status_code,
                    "reason": f"LinkedIn API retornou {resp.status_code}: {resp.text[:220]}",
                }
        except Exception as exc:
            return {"connected": False, "reason": str(exc)}

    async def create_post(
        self,
        text: str,
        link_url: str | None = None,
        title: str | None = None,
    ) -> dict[str, Any]:
        """Publishes a public post to LinkedIn via /v2/ugcPosts (only after HITL approval)."""
        if not self.is_configured:
            return {"executed": False, "status": "draft", "reason": "Access token não configurado."}

        person_urn = self.person_urn
        if not person_urn:
            prof = await self.get_profile()
            person_urn = prof.get("person_urn") or ""
        if not person_urn:
            return {"executed": False, "status": "error", "reason": "person_urn do LinkedIn ausente."}
        if not person_urn.startswith("urn:li:person:"):
            person_urn = f"urn:li:person:{person_urn}"

        share_content: dict[str, Any] = {
            "shareCommentary": {"text": text},
            "shareMediaCategory": "ARTICLE" if link_url else "NONE",
        }
        if link_url:
            media_entry: dict[str, Any] = {"status": "READY", "originalUrl": link_url}
            if title:
                media_entry["title"] = {"text": title}
            share_content["media"] = [media_entry]

        payload = {
            "author": person_urn,
            "lifecycleState": "PUBLISHED",
            "specificContent": {"com.linkedin.ugc.ShareContent": share_content},
            "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{LINKEDIN_API_BASE}/v2/ugcPosts",
                json=payload,
                headers=self._headers(),
            )
            if resp.status_code in (200, 201):
                data = resp.json() if resp.text else {}
                post_id = data.get("id") or resp.headers.get("x-restli-id") or "unknown"
                return {
                    "executed": True,
                    "status": "published",
                    "post_id": post_id,
                    "post_url": f"https://www.linkedin.com/feed/update/{post_id}" if post_id != "unknown" else None,
                }
            return {
                "executed": False,
                "status": "error",
                "status_code": resp.status_code,
                "error_detail": resp.text[:300],
            }

    async def comment_on_post(self, post_urn: str, comment_text: str) -> dict[str, Any]:
        """Publishes a comment on a specific LinkedIn post URN."""
        if not self.is_configured:
            return {"executed": False, "status": "draft", "reason": "Access token não configurado."}

        person_urn = self.person_urn
        if not person_urn:
            prof = await self.get_profile()
            person_urn = prof.get("person_urn") or "urn:li:person:me"
        elif not person_urn.startswith("urn:li:person:"):
            person_urn = f"urn:li:person:{person_urn}"

        encoded_urn = urllib.parse.quote(post_urn)
        endpoint = f"{LINKEDIN_API_BASE}/v2/socialActions/{encoded_urn}/comments"
        payload = {"actor": person_urn, "message": {"text": comment_text}}

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(endpoint, json=payload, headers=self._headers())
            if resp.status_code in (200, 201):
                return {"executed": True, "status": "published", "post_urn": post_urn}
            return {
                "executed": False,
                "status": "error",
                "status_code": resp.status_code,
                "error_detail": resp.text[:300],
            }
