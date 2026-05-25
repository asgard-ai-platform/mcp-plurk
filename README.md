# mcp-plurk

A minimal Plurk MCP server for reading your timeline and posting while you work.

## Features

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

This server expects a Plurk app and a permanent user access token.

1. Create a Plurk app at `https://www.plurk.com/PlurkApp/`.
2. Open `https://www.plurk.com/OAuth/test`.
3. Generate a permanent access token for your own account.
4. Export these environment variables:

```bash
export PLURK_CONSUMER_KEY="your-consumer-key"
export PLURK_CONSUMER_SECRET="your-consumer-secret"
export PLURK_ACCESS_TOKEN="your-access-token"
export PLURK_ACCESS_TOKEN_SECRET="your-access-token-secret"
```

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
        "PLURK_CONSUMER_SECRET": "your-consumer-secret",
        "PLURK_ACCESS_TOKEN": "your-access-token",
        "PLURK_ACCESS_TOKEN_SECRET": "your-access-token-secret"
      }
    }
  }
}
```

## Notes

- This server uses Plurk API 2.0 over OAuth 1.0a.
- It uses stdio transport, so runtime logs go to stderr only.
- The current implementation focuses on the core posting and reading workflow first.
