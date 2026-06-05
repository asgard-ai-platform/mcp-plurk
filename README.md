# MCP Plurk

[![PyPI version](https://img.shields.io/pypi/v/mcp-plurk)](https://pypi.org/project/mcp-plurk/)
[![Python versions](https://img.shields.io/pypi/pyversions/mcp-plurk)](https://pypi.org/project/mcp-plurk/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![GitHub stars](https://img.shields.io/github/stars/asgard-ai-platform/mcp-plurk)](https://github.com/asgard-ai-platform/mcp-plurk/stargazers)
[![GitHub issues](https://img.shields.io/github/issues/asgard-ai-platform/mcp-plurk)](https://github.com/asgard-ai-platform/mcp-plurk/issues)
[![GitHub last commit](https://img.shields.io/github/last-commit/asgard-ai-platform/mcp-plurk)](https://github.com/asgard-ai-platform/mcp-plurk/commits/main)
[![MCP](https://img.shields.io/badge/MCP-compatible-blue)](https://modelcontextprotocol.io/)

[繁體中文](README.zh-TW.md)

An open-source [MCP (Model Context Protocol)](https://modelcontextprotocol.io/) server that wraps the [Plurk API 2.0](https://www.plurk.com/PlurkApp/) into 15 AI-callable tools for reading your timeline and posting while you work.

Built for [Claude Code](https://claude.ai/code), Claude Cowork, and any MCP-compatible AI client. Enables AI agents to read Plurk timelines, post new plurks, respond to conversations, search public plurks, and manage OAuth authentication.

## What This Does

- **15 ready-to-use tools** for timeline reading, posting, searching, and OAuth management
- **MCP server** (stdio JSON-RPC 2.0) — plug into Claude Code and start interacting with Plurk
- **Built-in OAuth flow** with local callback server — no manual token copying needed
- **Zero external dependencies** beyond Python 3.14+ standard library, `httpx`, `oauthlib`, and `mcp`
- **Designed for AI agents** — structured JSON output with natural language-friendly parameters

## API Reference

This project is built on [Plurk API 2.0](https://www.plurk.com/PlurkApp/).

- API Documentation: https://www.plurk.com/PlurkApp/
- Authentication: OAuth 1.0a
- Base URL: `https://www.plurk.com/`

You need a valid Plurk app key and secret from a Plurk developer account. Refer to the [Plurk App](https://www.plurk.com/PlurkApp/) page for how to obtain one.

---

## Quick Start

### Install

```bash
pip install mcp-plurk
```

Or use uv (no install needed):

```bash
uvx --from mcp-plurk mcp-plurk
```

Install from source:

```bash
uv sync
```

Or install from source:

```bash
git clone https://github.com/asgard-ai-platform/mcp-plurk.git
cd mcp-plurk
uv sync
```

Set your Plurk app credentials:

```bash
export PLURK_CONSUMER_KEY="your-consumer-key"
export PLURK_CONSUMER_SECRET="your-consumer-secret"
```

### Use with Claude Code

Add the server via the Claude CLI:

```bash
claude mcp add --transport stdio plurk -- uv run mcp-plurk
```

Or with the environment variables inline:

```bash
claude mcp add --transport stdio plurk -e PLURK_CONSUMER_KEY=your_key -e PLURK_CONSUMER_SECRET=your_secret -- uv run mcp-plurk
```

If you clone the repo locally, the `.mcp.json` config will be auto-detected by Claude Code and all 15 tools become available immediately.

### Use with Claude Desktop

Add to your `claude_desktop_config.json`:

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

---

## Credentials

This server supports two auth modes:

1. **Minimal setup**: only set your Plurk app key/secret, then use the built-in OAuth tools
2. **Direct setup**: also set a permanent access token and secret yourself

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

## Tools (15)

### Auth & Configuration (6)

| Tool | Description |
|------|-------------|
| `auth_status` | Inspect app and token configuration state |
| `get_authorization_url` | Start OAuth and get the Plurk approval URL |
| `start_local_oauth` | Start `localhost:8000/callback` style OAuth flow |
| `wait_for_local_oauth_callback` | Wait for browser callback and finish OAuth |
| `stop_local_oauth_server` | Stop the temporary local callback server |
| `finish_oauth` | Exchange the authorized request token for a permanent token |

### Account (2)

| Tool | Description |
|------|-------------|
| `whoami` | Inspect the authenticated Plurk account |
| `check_token` | Verify the configured access token |

### Timeline (3)

| Tool | Description |
|------|-------------|
| `list_plurks` | Read recent timeline plurks |
| `get_unread_count` | Inspect unread counters |
| `post_plurk` | Publish a new plurk |

### Responses (2)

| Tool | Description |
|------|-------------|
| `respond_to_plurk` | Reply to an existing plurk |
| `get_responses` | Fetch a plurk's responses |

### Public (2)

| Tool | Description |
|------|-------------|
| `search_public_plurks` | Search public plurks |
| `get_public_profile` | Inspect a public user profile |

## Notes

- This server uses Plurk API 2.0 over OAuth 1.0a.
- It uses stdio transport, so runtime logs go to stderr only.
- Access tokens obtained via the built-in OAuth flow are stored in `.plurk-auth.json`.
- Environment variables still override the locally stored access token if both exist.

## License

MIT
