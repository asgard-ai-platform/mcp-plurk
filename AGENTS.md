# Agent Notes

## Repo Shape

- This repo is a single-file Python MCP server. The real entrypoint is `main.py` via the `mcp-plurk` script defined in `pyproject.toml`.
- There is no package directory. `tool.uv.package = true` and Hatch are configured so `uv run mcp-plurk` works even though the app is just `main.py`.

## Run And Verify

- Install deps with `uv sync`.
- Run the server with `uv run mcp-plurk`.
- The checked-in local MCP config uses `uv run --env-file .env mcp-plurk` from `.mcp.json`.
- Fast verification is `python3 -m py_compile main.py` and `uv run python -c "import main; print('import ok')"`.

## Auth And Local State

- Required app env vars are `PLURK_CONSUMER_KEY` and `PLURK_CONSUMER_SECRET`.
- User tokens can come from env, but the built-in OAuth flow also stores them locally in `.plurk-auth.json`.
- `.plurk-auth.json` is intentionally ignored and should not be committed.
- Env access tokens override the locally stored token if both exist.

## OAuth Workflow

- Preferred flow is the built-in local callback server, not manual verifier copy/paste.
- Default local OAuth callback is `http://localhost:8000/callback`.
- Tools involved are `start_local_oauth`, `wait_for_local_oauth_callback`, and `stop_local_oauth_server`.
- If you change the callback flow, keep README and tool behavior aligned; the docs currently treat the localhost callback server as the recommended path.

## MCP / Runtime Gotchas

- This is a stdio MCP server, so do not add stdout logging or `print()` for diagnostics. Logging is configured to stderr on purpose.
- The repo currently has no test suite, CI, linter, or formatter config. Do not invent repo commands that do not exist.

## Files Worth Reading First

- `main.py`: all server logic, OAuth state handling, and MCP tools live here.
- `README.md`: user-facing setup and the expected OAuth flow.
- `.mcp.json`: the local launch command agents should mirror when testing configuration changes.
