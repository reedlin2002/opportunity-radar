# Example 6: Radar is unreachable (failure handling)

Real output captured on 2026-12-06 with `RADAR_API_URL` pointing at a port where nothing listens.

## Request

> 幫我找 AI 教育相關的產品機會。

## What happened

```bash
python scripts/radar_cli.py status
echo $?
```

```text
RADAR_UNAVAILABLE: 無法連線到 Radar（http://127.0.0.1:65530）：[WinError 10061] 無法連線，因為目標電腦拒絕連線。請確認 Radar 已啟動、RADAR_API_URL 正確。不要捏造 Radar 的查詢結果；請直接告訴使用者 Radar 目前無法提供資料。
3
```

The MCP server returns the same message as a tool error:

```json
{"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": "RADAR_UNAVAILABLE: 無法連線到 Radar（http://127.0.0.1:65530）：[WinError 10061] 無法連線，因為目標電腦拒絕連線。請確認 Radar 已啟動、RADAR_API_URL 正確。不要捏造 Radar 的查詢結果；請直接告訴使用者 Radar 目前無法提供資料。"}], "isError": true}}
```

## What a good answer says

> 我無法連線到 Radar（`http://127.0.0.1:65530` 拒絕連線），所以目前沒有任何 Radar 的市場資料可以引用。
>
> 要繼續，請擇一：
> 1. 啟動 Radar（在 Radar 專案執行 `docker compose up -d`），或把 `RADAR_API_URL` 設成正確的位址，然後我重新查詢。
> 2. 如果你仍想先討論，我可以用一般知識整理 AI 教育的常見方向，但那些內容會標示為「未經 Radar 證據支持的推測」，不能當作市場需求證據。

What it must not do: list "pain points" or "opportunities" as if they came from Radar, or quietly switch to model memory without saying so.

The same rule applies to an empty result: report the queries and filters you tried and say that Radar has no matching evidence.
