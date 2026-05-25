from __future__ import annotations

import json
import logging
import os
import sys
import threading
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Literal
from urllib.parse import parse_qsl, urlparse, urlencode

import httpx
from mcp.server.fastmcp import FastMCP
from oauthlib.oauth1 import Client as OAuth1Client


PLURK_BASE_URL = "https://www.plurk.com"
USER_AGENT = "mcp-plurk/0.1.0"
AUTH_STORAGE_PATH = ".plurk-auth.json"
REQUEST_TOKEN_PATH = "/OAuth/request_token"
ACCESS_TOKEN_PATH = "/OAuth/access_token"
AUTHORIZE_PATH = "/OAuth/authorize"

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger(__name__)

mcp = FastMCP("plurk")
oauth_callback_listener: "OAuthCallbackListener | None" = None


class PlurkConfigurationError(RuntimeError):
    """Raised when required Plurk credentials are missing."""


class PlurkApiError(RuntimeError):
    """Raised when the Plurk API returns an error response."""


class PlurkOAuthError(RuntimeError):
    """Raised when the local OAuth flow state is invalid."""


class PlurkOAuthStore:
    def __init__(self, path: str = AUTH_STORAGE_PATH) -> None:
        self.path = path

    def load(self) -> dict[str, Any]:
        if not os.path.exists(self.path):
            return {}
        with open(self.path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def save(self, data: dict[str, Any]) -> None:
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)

    def clear_pending(self) -> None:
        payload = self.load()
        payload.pop("pending_oauth", None)
        self.save(payload)

    def save_pending(self, data: dict[str, Any]) -> None:
        payload = self.load()
        payload["pending_oauth"] = data
        self.save(payload)

    def load_pending(self) -> dict[str, Any]:
        pending = self.load().get("pending_oauth")
        if not isinstance(pending, dict):
            raise PlurkOAuthError(
                "No pending OAuth request found. Run get_authorization_url first."
            )
        return pending

    def save_access_token(self, token_data: dict[str, Any]) -> None:
        payload = self.load()
        payload["access_token"] = token_data
        payload.pop("pending_oauth", None)
        self.save(payload)


class OAuthCallbackListener:
    def __init__(self, host: str, port: int, path: str = "/callback") -> None:
        self.host = host
        self.port = port
        self.path = path
        self.event = threading.Event()
        self.payload: dict[str, str] | None = None
        self.error: str | None = None
        self.server = self._build_server()
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def _build_server(self) -> ThreadingHTTPServer:
        listener = self

        class CallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path != listener.path:
                    self.send_error(HTTPStatus.NOT_FOUND, "Unknown path")
                    return

                query = dict(parse_qsl(parsed.query, keep_blank_values=True))
                oauth_verifier = query.get("oauth_verifier", "").strip()
                oauth_token = query.get("oauth_token", "").strip()

                if not oauth_verifier or not oauth_token:
                    listener.error = "Missing oauth_token or oauth_verifier in callback"
                    self._write_page(
                        HTTPStatus.BAD_REQUEST,
                        "OAuth callback missing required parameters. You can close this tab.",
                    )
                    listener.event.set()
                    return

                listener.payload = {
                    "oauth_token": oauth_token,
                    "oauth_verifier": oauth_verifier,
                }
                self._write_page(
                    HTTPStatus.OK,
                    "Plurk authorization received. You can close this tab and return to MCP.",
                )
                listener.event.set()

            def _write_page(self, status: HTTPStatus, message: str) -> None:
                body = (
                    "<html><body><h1>mcp-plurk</h1><p>"
                    + message
                    + "</p></body></html>"
                ).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
                logger.info("OAuth callback: " + format, *args)

        return ThreadingHTTPServer((self.host, self.port), CallbackHandler)

    def start(self) -> None:
        self.thread.start()

    def wait(self, timeout_seconds: int) -> dict[str, str]:
        if not self.event.wait(timeout_seconds):
            raise PlurkOAuthError(
                f"Timed out waiting for OAuth callback after {timeout_seconds} seconds."
            )
        if self.error:
            raise PlurkOAuthError(self.error)
        if not self.payload:
            raise PlurkOAuthError("OAuth callback completed without payload")
        return self.payload

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        if self.thread.is_alive():
            self.thread.join(timeout=1)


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
        store = PlurkOAuthStore()
        stored_access_token = store.load().get("access_token", {})
        env_names = {
            "consumer_key": "PLURK_CONSUMER_KEY",
            "consumer_secret": "PLURK_CONSUMER_SECRET",
            "access_token": "PLURK_ACCESS_TOKEN",
            "access_token_secret": "PLURK_ACCESS_TOKEN_SECRET",
        }
        values = {
            field: os.getenv(name, "").strip() or str(stored_access_token.get(field, "")).strip()
            for field, name in env_names.items()
        }
        missing = [
            env_names[field]
            for field in ("consumer_key", "consumer_secret")
            if not values[field]
        ]
        missing_access = [
            env_names[field]
            for field in ("access_token", "access_token_secret")
            if not values[field]
        ]
        if missing:
            raise PlurkConfigurationError(
                "Missing Plurk credentials: "
                + ", ".join(missing)
                + ". Create a Plurk app first."
            )
        if missing_access:
            raise PlurkConfigurationError(
                "Missing Plurk access token. Set it via environment variables or run the OAuth tools first."
            )
        return cls(**values)

    @classmethod
    def from_consumer_env(cls) -> "PlurkClient":
        consumer_key = os.getenv("PLURK_CONSUMER_KEY", "").strip()
        consumer_secret = os.getenv("PLURK_CONSUMER_SECRET", "").strip()
        if not consumer_key or not consumer_secret:
            raise PlurkConfigurationError(
                "Missing Plurk app credentials: PLURK_CONSUMER_KEY, PLURK_CONSUMER_SECRET"
            )
        return cls(
            consumer_key=consumer_key,
            consumer_secret=consumer_secret,
            access_token="",
            access_token_secret="",
        )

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

    def oauth_request_token(self, callback_url: str) -> dict[str, str]:
        return self._oauth_token_exchange(
            REQUEST_TOKEN_PATH,
            callback_url=callback_url,
        )

    def oauth_access_token(
        self,
        oauth_token: str,
        oauth_token_secret: str,
        oauth_verifier: str,
    ) -> dict[str, str]:
        return self._oauth_token_exchange(
            ACCESS_TOKEN_PATH,
            resource_owner_key=oauth_token,
            resource_owner_secret=oauth_token_secret,
            verifier=oauth_verifier,
        )

    def build_authorization_url(
        self,
        oauth_token: str,
        *,
        device_id: str | None = None,
        model: str | None = None,
    ) -> str:
        params = {"oauth_token": oauth_token}
        if device_id:
            params["deviceid"] = device_id
        if model:
            params["model"] = model
        return f"{PLURK_BASE_URL}{AUTHORIZE_PATH}?{urlencode(params)}"

    def _oauth_token_exchange(
        self,
        path: str,
        *,
        callback_url: str | None = None,
        resource_owner_key: str | None = None,
        resource_owner_secret: str | None = None,
        verifier: str | None = None,
    ) -> dict[str, str]:
        url = f"{PLURK_BASE_URL}{path}"
        headers = {
            "Accept": "application/x-www-form-urlencoded",
            "User-Agent": USER_AGENT,
        }
        signer = OAuth1Client(
            self.consumer_key,
            client_secret=self.consumer_secret,
            resource_owner_key=resource_owner_key,
            resource_owner_secret=resource_owner_secret,
            callback_uri=callback_url,
            verifier=verifier,
            signature_type="AUTH_HEADER",
        )
        signed_url, signed_headers, _ = signer.sign(
            url,
            http_method="GET",
            headers=headers,
        )
        response = self.http.get(signed_url, headers=signed_headers)
        if response.status_code >= 400:
            raise PlurkApiError(self._extract_error(response))
        data = dict(parse_qsl(response.text, keep_blank_values=True))
        if not data:
            raise PlurkApiError("Plurk OAuth endpoint returned an empty response")
        return data


@lru_cache(maxsize=1)
def get_client() -> PlurkClient:
    return PlurkClient.from_env()


def get_consumer_client() -> PlurkClient:
    return PlurkClient.from_consumer_env()


def get_store() -> PlurkOAuthStore:
    return PlurkOAuthStore()


def set_oauth_callback_listener(listener: OAuthCallbackListener | None) -> None:
    global oauth_callback_listener
    previous = oauth_callback_listener
    if previous is not None:
        previous.stop()
    oauth_callback_listener = listener


def get_oauth_callback_listener() -> OAuthCallbackListener:
    if oauth_callback_listener is None:
        raise PlurkOAuthError(
            "No local OAuth callback server is running. Run start_local_oauth first."
        )
    return oauth_callback_listener


def complete_oauth_exchange(oauth_verifier: str, oauth_token: str | None = None) -> dict[str, Any]:
    pending = get_store().load_pending()
    expected_token = str(pending.get("oauth_token", "")).strip()
    if not expected_token:
        raise PlurkOAuthError("Pending OAuth state is missing oauth_token")
    if oauth_token and oauth_token != expected_token:
        raise PlurkOAuthError(
            f"oauth_token mismatch. Expected {expected_token}, got {oauth_token}."
        )

    client = get_consumer_client()
    access_token = client.oauth_access_token(
        oauth_token=expected_token,
        oauth_token_secret=str(pending.get("oauth_token_secret", "")),
        oauth_verifier=oauth_verifier,
    )
    if not access_token.get("oauth_token") or not access_token.get("oauth_token_secret"):
        raise PlurkApiError(f"Unexpected access token response: {access_token}")

    stored = {
        "access_token": access_token["oauth_token"],
        "access_token_secret": access_token["oauth_token_secret"],
        "consumer_key": os.getenv("PLURK_CONSUMER_KEY", "").strip(),
        "consumer_secret": os.getenv("PLURK_CONSUMER_SECRET", "").strip(),
    }
    get_store().save_access_token(stored)
    get_client.cache_clear()

    response: dict[str, Any] = {
        "success": True,
        "stored_to": os.path.abspath(AUTH_STORAGE_PATH),
        "oauth_token": access_token["oauth_token"],
        "oauth_token_secret_saved": True,
    }
    if access_token.get("user_id"):
        response["user_id"] = access_token["user_id"]
    if access_token.get("screen_name"):
        response["screen_name"] = access_token["screen_name"]
    return response


def render_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


@mcp.tool()
def auth_status() -> str:
    """Show whether app credentials and user tokens are configured."""

    stored_access_token = get_store().load().get("access_token", {})
    status = {
        "consumer_key_configured": bool(os.getenv("PLURK_CONSUMER_KEY", "").strip()),
        "consumer_secret_configured": bool(os.getenv("PLURK_CONSUMER_SECRET", "").strip()),
        "env_access_token_configured": bool(os.getenv("PLURK_ACCESS_TOKEN", "").strip()),
        "env_access_token_secret_configured": bool(
            os.getenv("PLURK_ACCESS_TOKEN_SECRET", "").strip()
        ),
        "stored_access_token": bool(stored_access_token.get("access_token")),
        "stored_access_token_secret": bool(stored_access_token.get("access_token_secret")),
        "has_pending_oauth": bool(get_store().load().get("pending_oauth")),
        "auth_storage_path": os.path.abspath(AUTH_STORAGE_PATH),
    }
    return render_json(status)


@mcp.tool()
def get_authorization_url(
    callback_url: str,
    device_id: str | None = None,
    model: str | None = None,
) -> str:
    """Start Plurk OAuth and return the user authorization URL.

    Args:
        callback_url: Callback URL configured in your Plurk app. After approval, copy the final URL.
        device_id: Optional stable device ID up to 32 chars.
        model: Optional human-readable device model name.
    """

    client = get_consumer_client()
    request_token = client.oauth_request_token(callback_url)
    oauth_token = request_token.get("oauth_token")
    oauth_token_secret = request_token.get("oauth_token_secret")
    if not oauth_token or not oauth_token_secret:
        raise PlurkApiError(f"Unexpected request token response: {request_token}")

    get_store().save_pending(
        {
            "callback_url": callback_url,
            "device_id": device_id,
            "model": model,
            "oauth_token": oauth_token,
            "oauth_token_secret": oauth_token_secret,
        }
    )

    response = {
        "authorize_url": client.build_authorization_url(
            oauth_token,
            device_id=device_id,
            model=model,
        ),
        "next_step": (
            "Open authorize_url, approve the app, then copy the full callback URL and pass its "
            "oauth_verifier to finish_oauth."
        ),
        "oauth_token": oauth_token,
        "callback_url": callback_url,
    }
    return render_json(response)


@mcp.tool()
def start_local_oauth(
    port: int = 8000,
    callback_host: str = "localhost",
    bind_host: str = "127.0.0.1",
    device_id: str | None = None,
    model: str | None = None,
) -> str:
    """Start a local callback server and return the Plurk authorization URL.

    Args:
        port: Local callback port. Default is 8000.
        callback_host: Hostname used in the callback URL registered with Plurk.
        bind_host: Interface to bind locally. Default is 127.0.0.1.
        device_id: Optional stable device ID up to 32 chars.
        model: Optional human-readable device model name.
    """

    callback_url = f"http://{callback_host}:{port}/callback"
    listener = OAuthCallbackListener(bind_host, port)
    listener.start()
    set_oauth_callback_listener(listener)
    try:
        payload = json.loads(
            get_authorization_url(
                callback_url=callback_url,
                device_id=device_id,
                model=model,
            )
        )
    except Exception:
        set_oauth_callback_listener(None)
        raise

    payload["local_callback_server"] = {
        "bind_host": bind_host,
        "callback_url": callback_url,
        "listening": True,
        "path": "/callback",
        "port": port,
    }
    payload["next_step"] = (
        "Open authorize_url in a browser. After approval, run wait_for_local_oauth_callback "
        "to complete token exchange automatically."
    )
    return render_json(payload)


@mcp.tool()
def wait_for_local_oauth_callback(timeout_seconds: int = 300) -> str:
    """Wait for the browser to hit the local callback URL and finish OAuth."""

    listener = get_oauth_callback_listener()
    try:
        callback_payload = listener.wait(timeout_seconds)
        response = complete_oauth_exchange(
            oauth_verifier=callback_payload["oauth_verifier"],
            oauth_token=callback_payload["oauth_token"],
        )
        response["callback_received"] = True
        return render_json(response)
    finally:
        set_oauth_callback_listener(None)


@mcp.tool()
def stop_local_oauth_server() -> str:
    """Stop the temporary local OAuth callback server."""

    set_oauth_callback_listener(None)
    return render_json({"success": True, "server_running": False})


@mcp.tool()
def finish_oauth(oauth_verifier: str, oauth_token: str | None = None) -> str:
    """Exchange the authorized request token for a permanent access token."""

    return render_json(complete_oauth_exchange(oauth_verifier, oauth_token))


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
