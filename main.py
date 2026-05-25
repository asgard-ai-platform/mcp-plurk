from __future__ import annotations

import json
import logging
import os
import sys
from functools import lru_cache
from typing import Any, Literal
from urllib.parse import urlencode

import httpx
from mcp.server.fastmcp import FastMCP
from oauthlib.oauth1 import Client as OAuth1Client


PLURK_BASE_URL = "https://www.plurk.com"
USER_AGENT = "mcp-plurk/0.1.0"

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger(__name__)

mcp = FastMCP("plurk")


class PlurkConfigurationError(RuntimeError):
    """Raised when required Plurk credentials are missing."""


class PlurkApiError(RuntimeError):
    """Raised when the Plurk API returns an error response."""


class PlurkClient:
    def __init__(
        self,
        consumer_key: str,
        consumer_secret: str,
        access_token: str,
        access_token_secret: str,
    ) -> None:
        self.consumer_key = consumer_key
        self.consumer_secret = consumer_secret
        self.access_token = access_token
        self.access_token_secret = access_token_secret
        self.http = httpx.Client(
            timeout=30.0,
            headers={
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
        )

    @classmethod
    def from_env(cls) -> "PlurkClient":
        env_names = {
            "consumer_key": "PLURK_CONSUMER_KEY",
            "consumer_secret": "PLURK_CONSUMER_SECRET",
            "access_token": "PLURK_ACCESS_TOKEN",
            "access_token_secret": "PLURK_ACCESS_TOKEN_SECRET",
        }
        values = {field: os.getenv(name, "").strip() for field, name in env_names.items()}
        missing = [name for field, name in env_names.items() if not values[field]]
        if missing:
            raise PlurkConfigurationError(
                "Missing Plurk credentials: "
                + ", ".join(missing)
                + ". Generate a permanent token from https://www.plurk.com/OAuth/test ."
            )
        return cls(**values)

    def request(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        method: Literal["GET", "POST"] = "POST",
    ) -> dict[str, Any] | list[Any]:
        normalized = {
            key: self._normalize_value(value)
            for key, value in (params or {}).items()
            if value is not None
        }
        url = f"{PLURK_BASE_URL}{path}"
        headers: dict[str, str] = {
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        body: str | None = None

        if method == "GET":
            if normalized:
                url = f"{url}?{urlencode(normalized, doseq=True)}"
        else:
            body = urlencode(normalized, doseq=True)
            headers["Content-Type"] = "application/x-www-form-urlencoded"

        signer = OAuth1Client(
            self.consumer_key,
            client_secret=self.consumer_secret,
            resource_owner_key=self.access_token,
            resource_owner_secret=self.access_token_secret,
            signature_type="AUTH_HEADER",
        )
        signed_url, signed_headers, signed_body = signer.sign(
            url,
            http_method=method,
            headers=headers,
            body=body,
        )

        response = self.http.request(
            method,
            signed_url,
            headers=signed_headers,
            content=signed_body,
        )

        if response.status_code >= 400:
            raise PlurkApiError(self._extract_error(response))

        if not response.content:
            return {}

        try:
            return response.json()
        except ValueError as exc:
            raise PlurkApiError("Plurk returned a non-JSON response") from exc

    @staticmethod
    def _normalize_value(value: Any) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (list, dict)):
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        return str(value)

    @staticmethod
    def _extract_error(response: httpx.Response) -> str:
        try:
            payload = response.json()
        except ValueError:
            payload = response.text

        if isinstance(payload, dict) and payload.get("error_text"):
            detail = payload["error_text"]
        else:
            detail = payload

        return f"Plurk API error ({response.status_code}): {detail}"


@lru_cache(maxsize=1)
def get_client() -> PlurkClient:
    return PlurkClient.from_env()


def render_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


@mcp.tool()
def whoami() -> str:
    """Return the authenticated Plurk account profile."""

    return render_json(get_client().request("/APP/Users/me", method="GET"))


@mcp.tool()
def check_token() -> str:
    """Validate the configured Plurk access token."""

    return render_json(get_client().request("/APP/checkToken", method="GET"))


@mcp.tool()
def list_plurks(
    limit: int = 10,
    offset: str | None = None,
    timeline_filter: Literal[
        "my",
        "responded",
        "private",
        "favorite",
        "replurked",
        "mentioned",
    ]
    | None = None,
) -> str:
    """List recent plurks from the authenticated timeline.

    Args:
        limit: Maximum number of plurks to return.
        offset: Return plurks older than this timestamp, e.g. 2009-6-20T21:55:34.
        timeline_filter: Optional Plurk timeline filter.
    """

    params = {
        "limit": limit,
        "offset": offset,
        "filter": timeline_filter,
    }
    return render_json(get_client().request("/APP/Timeline/getPlurks", params=params, method="GET"))


@mcp.tool()
def get_unread_count() -> str:
    """Return unread counts for the authenticated timeline."""

    return render_json(get_client().request("/APP/Polling/getUnreadCount", method="GET"))


@mcp.tool()
def post_plurk(
    content: str,
    qualifier: str = "says",
    limited_to: list[int] | None = None,
    no_comments: Literal[0, 1, 2] = 0,
    lang: str | None = None,
) -> str:
    """Post a new plurk.

    Args:
        content: Raw plurk text.
        qualifier: English qualifier, for example says or thinks.
        limited_to: Optional user ID list for private plurks. Use [0] for friends-only.
        no_comments: 0 allows comments, 1 disables, 2 allows friends only.
        lang: Optional language code like en or zh_TW.
    """

    params = {
        "content": content,
        "qualifier": qualifier,
        "limited_to": limited_to,
        "no_comments": no_comments,
        "lang": lang,
    }
    return render_json(get_client().request("/APP/Timeline/plurkAdd", params=params))


@mcp.tool()
def respond_to_plurk(plurk_id: int, content: str, qualifier: str = "says") -> str:
    """Reply to an existing plurk."""

    params = {
        "plurk_id": plurk_id,
        "content": content,
        "qualifier": qualifier,
    }
    return render_json(get_client().request("/APP/Responses/responseAdd", params=params))


@mcp.tool()
def get_responses(plurk_id: int, from_response: int = 0, count: int = 20) -> str:
    """Fetch responses for a plurk."""

    params = {
        "plurk_id": plurk_id,
        "from_response": from_response,
        "count": count,
    }
    return render_json(get_client().request("/APP/Responses/get", params=params, method="GET"))


@mcp.tool()
def search_public_plurks(query: str, offset: int | None = None) -> str:
    """Search public plurks without needing timeline context."""

    params = {
        "query": query,
        "offset": offset,
    }
    return render_json(get_client().request("/APP/PlurkSearch/search", params=params, method="GET"))


@mcp.tool()
def get_public_profile(user_id: str) -> str:
    """Fetch a public Plurk profile by numeric ID or nickname."""

    return render_json(
        get_client().request(
            "/APP/Profile/getPublicProfile",
            params={"user_id": user_id},
            method="GET",
        )
    )


def main() -> None:
    logger.info("Starting Plurk MCP server")
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
