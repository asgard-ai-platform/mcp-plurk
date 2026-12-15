# mcp-plurk

一個精簡的 Plurk MCP server，讓你可以在工作流程中讀取河道、發噗與完成 OAuth 授權。

**15 個可供 AI 呼叫的工具**，涵蓋 Plurk 河道讀取、發文與 OAuth 管理。

[English](README.md)

## 快速開始

### 安裝

```bash
pip install mcp-plurk
```

或使用 uv（不需安裝）：

```bash
uvx mcp-plurk
```

或從原始碼安裝：

```bash
git clone https://github.com/asgard-ai-platform/mcp-plurk.git
cd mcp-plurk
uv sync
```

設定 Plurk app 憑證：

```bash
export PLURK_CONSUMER_KEY="your-consumer-key"
export PLURK_CONSUMER_SECRET="your-consumer-secret"
```

### 搭配 Claude Code 使用

透過 Claude CLI 新增 server：

```bash
claude mcp add --transport stdio plurk -- uvx mcp-plurk
```

或直接帶入環境變數：

```bash
claude mcp add --transport stdio plurk -e PLURK_CONSUMER_KEY=your_key -e PLURK_CONSUMER_SECRET=your_secret -- uvx mcp-plurk
```

若已在本機 clone 專案，Claude Code 會自動偵測 `.mcp.json` 設定，15 個工具即可立即使用。

### 搭配 Claude Desktop 使用

加入 `claude_desktop_config.json`：

```json
{
  "mcpServers": {
    "plurk": {
      "command": "uvx",
      "args": ["mcp-plurk"],
      "env": {
        "PLURK_CONSUMER_KEY": "your-consumer-key",
        "PLURK_CONSUMER_SECRET": "your-consumer-secret"
      }
    }
  }
}
```

需要 Python 3.14 以上；`uvx` 會自動取得相容的 Python 版本。

## 工具（15）

- `auth_status`: 檢查 app 與 token 設定狀態
- `get_authorization_url`: 啟動 OAuth 並取得 Plurk 授權網址
- `start_local_oauth`: 啟動 `localhost:8000/callback` 形式的本機 OAuth 流程
- `wait_for_local_oauth_callback`: 等待瀏覽器 callback 並完成 OAuth
- `stop_local_oauth_server`: 停止暫時啟動的本機 callback server
- `finish_oauth`: 用已授權的 request token 換取永久 access token
- `whoami`: 取得目前驗證帳號資訊
- `check_token`: 驗證目前設定的 access token 是否有效
- `list_plurks`: 讀取最近的 Plurk 河道內容
- `get_unread_count`: 取得未讀計數
- `post_plurk`: 發佈新的 plurk
- `respond_to_plurk`: 回覆指定 plurk
- `get_responses`: 取得 plurk 回應
- `search_public_plurks`: 搜尋公開 plurks
- `get_public_profile`: 取得公開使用者資料

## 憑證設定

這個 server 支援兩種驗證模式：

- 最小設定：只提供 Plurk app key/secret，再使用內建 OAuth 工具完成授權
- 直接設定：自行額外提供永久 access token 與 secret

1. 到 `https://www.plurk.com/PlurkApp/` 建立一個 Plurk app。
2. 匯出以下必要的 app 環境變數：

```bash
export PLURK_CONSUMER_KEY="your-consumer-key"
export PLURK_CONSUMER_SECRET="your-consumer-secret"
```

3. 你可以直接執行 OAuth 工具，或手動再匯出永久 access token：

```bash
export PLURK_ACCESS_TOKEN="your-access-token"
export PLURK_ACCESS_TOKEN_SECRET="your-access-token-secret"
```

## 內建 OAuth 流程

### 推薦：本機 callback server

1. 設定 `PLURK_CONSUMER_KEY` 與 `PLURK_CONSUMER_SECRET`。
2. 在你的 Plurk app 中，把 callback URL 設成 `http://localhost:8000/callback`。
3. 執行 `start_local_oauth()`。
4. 用瀏覽器打開回傳的 `authorize_url` 並完成授權。
5. 執行 `wait_for_local_oauth_callback()`。
6. 永久 token 會儲存在本機 `.plurk-auth.json`，之後會自動重用。

如有需要，你可以自訂 host 與 port，但預設流程是 `localhost:8000/callback`。

### 手動備援流程

1. 設定 `PLURK_CONSUMER_KEY` 與 `PLURK_CONSUMER_SECRET`。
2. 執行 `auth_status` 確認 app 憑證存在。
3. 使用已在 Plurk app 設定好的 callback URL 執行 `get_authorization_url`。
4. 用瀏覽器打開回傳的 `authorize_url` 並完成授權。
5. 複製最後導向的 callback URL，取出其中的 `oauth_verifier` query 參數。
6. 以該 `oauth_verifier` 執行 `finish_oauth`。
7. 永久 token 會儲存在本機 `.plurk-auth.json`，之後會自動重用。

callback URL 範例：

```text
http://localhost:8000/callback
```

授權後導向的 callback URL 範例：

```text
http://localhost:8000/callback?oauth_token=...&oauth_verifier=...
```

如果你使用手動備援流程，仍然需要從最終 URL 中把 `oauth_verifier` 複製到 `finish_oauth`。

## 本機執行

```bash
uv sync
uv run mcp-plurk
```

## 備註

- 這個 server 使用 Plurk API 2.0 與 OAuth 1.0a。
- 它使用 stdio transport，因此執行時日誌只會寫到 stderr。
- 透過內建 OAuth 流程取得的 access token 會儲存在 `.plurk-auth.json`。
- 若同時存在環境變數與本機儲存 token，會優先使用環境變數。
