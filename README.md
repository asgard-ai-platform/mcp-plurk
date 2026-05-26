# mcp-plurk

A minimal Plurk MCP server for reading your timeline and posting while you work.

**15 AI-callable tools** for Plurk timeline reading, posting, and OAuth management.

[繁體中文](README.zh-TW.md)

## Features

- `auth_status`: inspect app and token configuration state
- `get_authorization_url`: start OAuth and get the Plurk approval URL
- `start_local_oauth`: start `localhost:8000/callback` style OAuth flow
- `wait_for_local_oauth_callback`: wait for browser callback and finish OAuth
- `stop_local_oauth_server`: stop the temporary local callback server
- `finish_oauth`: exchange the authorized request token for a permanent token
- `whoami`: inspect the authenticated Plurk account
- `check_token`: verify the configured access token
- `list_plurks`: read recent timeline plurks
- `get_unread_count`: inspect unread counters
- `post_plurk`: publish a new plurk
- `respond_to_plurk`: reply to an existing plurk
- `get_responses`: fetch a plurk's responses
- `search_public_plurks`: search public plurks
- `get_public_profile`: inspect a public user profile

## Credentials

This server now supports two auth modes:

- minimal setup: only set your Plurk app key/secret, then use the built-in OAuth tools
- direct setup: also set a permanent access token and secret yourself

1. Create a Plurk app at `https://www.plurk.com/PlurkApp/`.
2. Export these required app environment variables:

```bash
export PLURK_CONSUMER_KEY="your-consumer-key"
export PLURK_CONSUMER_SECRET="your-consumer-secret"
```

3. Either run the OAuth tools, or also export a permanent access token manually:

```bash
export PLURK_ACCESS_TOKEN="your-access-token"
export PLURK_ACCESS_TOKEN_SECRET="your-access-token-secret"
```

## Built-in OAuth flow

### Recommended: local callback server

1. Set `PLURK_CONSUMER_KEY` and `PLURK_CONSUMER_SECRET`.
2. Configure your Plurk app callback URL as `http://localhost:8000/callback`.
3. Run `start_local_oauth()`.
4. Open the returned `authorize_url` in a browser and approve the app.
5. Run `wait_for_local_oauth_callback()`.
6. The permanent token is stored locally in `.plurk-auth.json` and reused automatically.

You can customize the port and host if needed, but `localhost:8000/callback` is the default workflow now.

### Manual fallback

1. Set `PLURK_CONSUMER_KEY` and `PLURK_CONSUMER_SECRET`.
2. Run `auth_status` to confirm the app credentials are present.
3. Run `get_authorization_url` with a callback URL already configured in your Plurk app.
4. Open the returned `authorize_url` in a browser and approve the app.
5. Copy the final callback URL and extract its `oauth_verifier` query parameter.
6. Run `finish_oauth` with that `oauth_verifier`.
7. The permanent token is stored locally in `.plurk-auth.json` and reused automatically.

Example callback URL:

```text
http://localhost:8000/callback
```

Example redirected callback URL after approval:

```text
http://localhost:8000/callback?oauth_token=...&oauth_verifier=...
```

If you use the manual fallback, you still need to copy the `oauth_verifier` from the final URL into `finish_oauth`.

## Run locally

```bash
uv sync
uv run mcp-plurk
```

## Claude Desktop MCP config

```json
{
  "mcpServers": {
    "plurk": {
      "command": "uv",
      "args": [
        "run",
        "mcp-plurk"
      ],
      "env": {
        "PLURK_CONSUMER_KEY": "your-consumer-key",
        "PLURK_CONSUMER_SECRET": "your-consumer-secret"
      }
    }
  }
}
```

## Notes

- This server uses Plurk API 2.0 over OAuth 1.0a.
- It uses stdio transport, so runtime logs go to stderr only.
- Access tokens obtained via the built-in OAuth flow are stored in `.plurk-auth.json`.
- Environment variables still override the locally stored access token if both exist.
