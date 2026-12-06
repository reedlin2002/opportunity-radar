# Setup and troubleshooting

## Contents

- Requirements
- Install the skill
- Point it at Radar
- MCP server (optional)
- Cloud agents and remote Radar
- Troubleshooting

## Requirements

- Python 3.9+ on PATH (`python` on Windows, `python3` on macOS/Linux). The scripts use only the standard library.
- A running Radar with the Agent API (`/api/agent/v1`, Radar 0.2+). Locally: `docker compose up -d` in the Radar repository, then sync sources once.

## Install the skill

Agent Skills are folders; the folder name must stay `radar-intelligence`. From a checkout of the Radar repository:

| Agent | User level (all projects) | Project level |
|---|---|---|
| Claude Code | `python skills/radar-intelligence/scripts/install.py --target claude` → `~/.claude/skills/` | `--target claude --project <repo>` → `<repo>/.claude/skills/` |
| GitHub Copilot (cloud agent, CLI, VS Code agent mode) | `--target copilot` → `~/.copilot/skills/` | `--target copilot --project <repo>` → `<repo>/.github/skills/` |
| Codex | `--target agents` → `~/.agents/skills/` | `--target agents --project <repo>` → `<repo>/.agents/skills/` |

Copilot also reads `.claude/skills/` and `.agents/skills/`, so one project-level copy in `.agents/skills/` serves Codex and Copilot. Re-run with `--force` to update. Copying the folder by hand works too.

## Point it at Radar

| Variable | Default | Purpose |
|---|---|---|
| `RADAR_API_URL` | `http://127.0.0.1:8000` | Radar base URL (with or without `/api`) |
| `RADAR_API_TOKEN` | — | Bearer token when the server sets `RADAR_AGENT_API_TOKENS` |
| `RADAR_TIMEOUT` | `20` | Seconds per request |

Check: `python "<skill-dir>/scripts/radar_cli.py" status`.

Keep tokens in the environment or the agent's secret store, never in files that are committed.

## MCP server (optional)

The CLI is enough for any agent with a shell. Register the MCP server when you prefer tools (or the agent has no shell). `install.py --print-mcp <client>` prints these with absolute paths filled in.

**Claude Code**

```bash
claude mcp add radar --scope user -e RADAR_API_URL=http://127.0.0.1:8000 -- python "/abs/path/radar-intelligence/scripts/radar_mcp.py"
```

**Codex** (`codex mcp add radar --env RADAR_API_URL=... -- python "/abs/path/.../radar_mcp.py"`, or `~/.codex/config.toml`):

```toml
[mcp_servers.radar]
command = "python3"
args = ["/abs/path/radar-intelligence/scripts/radar_mcp.py"]
env = { RADAR_API_URL = "http://127.0.0.1:8000" }
env_vars = ["RADAR_API_TOKEN"]
```

**GitHub Copilot CLI and VS Code** (`~/.copilot/mcp-config.json`, or `.mcp.json` at the workspace root):

```json
{
  "mcpServers": {
    "radar": {
      "type": "stdio",
      "command": "python3",
      "args": ["/abs/path/radar-intelligence/scripts/radar_mcp.py"],
      "env": { "RADAR_API_URL": "http://127.0.0.1:8000", "RADAR_API_TOKEN": "${RADAR_API_TOKEN:-}" },
      "tools": ["*"]
    }
  }
}
```

All tools are read-only and annotated `readOnlyHint: true`.

## Cloud agents and remote Radar

Cloud agents (Copilot cloud agent, Codex cloud) run on remote machines and **cannot reach `127.0.0.1` on your computer**. To use Radar from them:

1. Deploy Radar where the agent can reach it. The safest option is a separate agent-only service from the same image: `RADAR_AGENT_ONLY=true` serves only `/api/agent/v1` and `/api/health` (read-only), while the full API stays private.
2. Set `RADAR_AGENT_API_TOKENS=<long random token>` on the server (comma-separate several to rotate). With `RADAR_ENV=production` the Agent API refuses to serve without a token.
3. Store `RADAR_API_URL` and `RADAR_API_TOKEN` as agent secrets. For the Copilot cloud agent the names must start with `COPILOT_MCP_`, and the repository's MCP configuration (Settings → Copilot → MCP servers) looks like:

```json
{
  "mcpServers": {
    "radar": {
      "type": "local",
      "command": "python3",
      "args": [".github/skills/radar-intelligence/scripts/radar_mcp.py"],
      "env": { "RADAR_API_URL": "$COPILOT_MCP_RADAR_API_URL", "RADAR_API_TOKEN": "$COPILOT_MCP_RADAR_API_TOKEN" },
      "tools": ["get_source_status", "get_capabilities", "search_opportunities", "get_opportunity_details",
                "get_opportunity_evidence", "get_opportunity_history", "get_product_brief", "search_pain_points",
                "get_pain_point_cluster", "search_signals", "get_signal", "search_startups", "search_technologies",
                "get_market_trends"]
    }
  }
}
```

4. Add the Radar host to the agent's network/firewall allowlist if the platform restricts egress.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `RADAR_UNAVAILABLE` | Radar is not running or `RADAR_API_URL` is wrong. `curl $RADAR_API_URL/api/health` should return `{"status":"ok"...}`. |
| Every command `RADAR_NOT_FOUND` | The server is older than the Agent API; update Radar. |
| `RADAR_UNAUTHORIZED` | Set `RADAR_API_TOKEN` to one of the server's `RADAR_AGENT_API_TOKENS`. |
| `RADAR_NOT_CONFIGURED` | Production server without tokens: set `RADAR_AGENT_API_TOKENS` on the server. |
| `RADAR_RATE_LIMITED` | Default limit is 120 requests/minute per client (`RADAR_AGENT_RATE_LIMIT_PER_MINUTE`). |
| `status` shows 0 signals | Radar has no data yet: open the Radar UI → 資料來源 → 同步全部來源. |
| `data_mode: fixture` | The server replays recorded test responses; do not present results as live. |
| First semantic query is slow | The embedding model loads on first use (a few seconds). |
| Garbled Chinese on Windows | The scripts force UTF-8 output; if piping elsewhere, set `PYTHONIOENCODING=utf-8`. |
