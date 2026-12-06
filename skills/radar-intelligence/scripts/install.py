#!/usr/bin/env python3
"""Install the radar-intelligence skill for Claude Code, GitHub Copilot or Codex, and print MCP settings.

    python install.py --target claude                      # ~/.claude/skills (all your projects)
    python install.py --target copilot                     # ~/.copilot/skills
    python install.py --target agents                      # ~/.agents/skills (Codex; also read by Copilot)
    python install.py --target copilot --project ../my-app # ../my-app/.github/skills (commit it for the cloud agent)
    python install.py --print-mcp codex                    # just print MCP settings for an installed copy

Standard library only. Copies SKILL.md, references/, scripts/ and examples/ (not tests or evals). An existing
radar-intelligence install is replaced only with --force; any other directory at the destination is never touched.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

SKILL_NAME = "radar-intelligence"
SOURCE = Path(__file__).resolve().parent.parent
INCLUDE = ("SKILL.md", "README.md", "references", "scripts", "examples")
USER_DIRS = {"claude": Path.home() / ".claude" / "skills", "copilot": Path.home() / ".copilot" / "skills",
             "agents": Path.home() / ".agents" / "skills"}
PROJECT_DIRS = {"claude": Path(".claude") / "skills", "copilot": Path(".github") / "skills",
                "agents": Path(".agents") / "skills"}
READ_ONLY_TOOLS = ["get_source_status", "get_capabilities", "search_opportunities", "get_opportunity_details",
                   "get_opportunity_evidence", "get_opportunity_history", "get_product_brief", "search_pain_points",
                   "get_pain_point_cluster", "search_signals", "get_signal", "search_startups", "search_technologies",
                   "get_market_trends"]


def destination(target: str, project: str | None) -> Path:
    if project:
        root = Path(project).expanduser().resolve()
        if not root.is_dir():
            raise SystemExit(f"找不到專案目錄：{root}")
        return root / PROJECT_DIRS[target] / SKILL_NAME
    return USER_DIRS[target] / SKILL_NAME


def is_radar_skill(path: Path) -> bool:
    skill = path / "SKILL.md"
    return skill.is_file() and f"name: {SKILL_NAME}" in skill.read_text(encoding="utf-8", errors="replace")


def install(dest: Path, force: bool, dry_run: bool) -> None:
    if dest.resolve() == SOURCE:
        raise SystemExit("來源與目的地相同，不需要安裝。")
    if dest.exists():
        if not is_radar_skill(dest):
            raise SystemExit(f"{dest} 已存在且不是 {SKILL_NAME}，為避免覆蓋其他檔案而停止。")
        if not force:
            raise SystemExit(f"{dest} 已安裝。加上 --force 以更新為目前版本。")
    print(f"{'[dry-run] ' if dry_run else ''}安裝 {SKILL_NAME} → {dest}")
    if dry_run:
        return
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*-workspace")
    for name in INCLUDE:
        src = SOURCE / name
        if src.is_dir():
            shutil.copytree(src, dest / name, ignore=ignore)
        elif src.is_file():
            shutil.copy2(src, dest / name)


def mcp_settings(client: str, script: Path, url: str) -> str:
    python = "python" if sys.platform == "win32" else "python3"
    path = str(script)
    if client == "claude":
        return (f'claude mcp add radar --scope user -e RADAR_API_URL={url} -- {python} "{path}"\n'
                "# 需要 Token 時再加上：-e RADAR_API_TOKEN=<token>（不要提交到版本控制）")
    if client == "codex":
        return (f'codex mcp add radar --env RADAR_API_URL={url} -- {python} "{path}"\n\n'
                "# 或寫入 ~/.codex/config.toml：\n"
                f"[mcp_servers.radar]\ncommand = \"{python}\"\nargs = [{json.dumps(path)}]\n"
                f"env = {{ RADAR_API_URL = \"{url}\" }}\nenv_vars = [\"RADAR_API_TOKEN\"]\n")
    if client in ("copilot-cli", "vscode"):
        config = {"mcpServers": {"radar": {"type": "stdio", "command": python, "args": [path],
                                           "env": {"RADAR_API_URL": url, "RADAR_API_TOKEN": "${RADAR_API_TOKEN:-}"},
                                           "tools": ["*"]}}}
        where = "~/.copilot/mcp-config.json（使用者）或工作區根目錄的 .mcp.json"
        return f"# {where}\n" + json.dumps(config, indent=2, ensure_ascii=False)
    if client == "copilot-cloud":
        config = {"mcpServers": {"radar": {"type": "local", "command": "python3",
                                           "args": [".github/skills/radar-intelligence/scripts/radar_mcp.py"],
                                           "env": {"RADAR_API_URL": "$COPILOT_MCP_RADAR_API_URL",
                                                   "RADAR_API_TOKEN": "$COPILOT_MCP_RADAR_API_TOKEN"},
                                           "tools": READ_ONLY_TOOLS}}}
        return ("# GitHub 儲存庫 Settings → Copilot → MCP servers。Cloud Agent 連不到你電腦上的 127.0.0.1：\n"
                "# Radar 必須部署在可公開連線的網址並設定 RADAR_AGENT_API_TOKENS；把網址與 Token 存成\n"
                "# Agents secrets：COPILOT_MCP_RADAR_API_URL、COPILOT_MCP_RADAR_API_TOKEN，並把 Radar 網域加入防火牆允許清單。\n"
                + json.dumps(config, indent=2, ensure_ascii=False))
    raise SystemExit(f"未知的用戶端：{client}")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--target", choices=sorted(USER_DIRS), help="claude、copilot 或 agents（Codex）")
    parser.add_argument("--project", help="安裝到這個專案（預設安裝到使用者層級）")
    parser.add_argument("--force", action="store_true", help="更新已安裝的 radar-intelligence")
    parser.add_argument("--dry-run", action="store_true", help="只顯示會做什麼")
    parser.add_argument("--print-mcp", choices=["claude", "codex", "copilot-cli", "vscode", "copilot-cloud"],
                        help="輸出 MCP 設定")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Radar 網址（寫進 MCP 設定）")
    args = parser.parse_args(argv)
    if not args.target and not args.print_mcp:
        parser.error("請指定 --target 或 --print-mcp")

    skill_dir = SOURCE
    if args.target:
        dest = destination(args.target, args.project)
        install(dest, args.force, args.dry_run)
        skill_dir = dest
        print("\n下一步：")
        print(f"  1. 確認 Radar 可連線：python \"{skill_dir / 'scripts' / 'radar_cli.py'}\" status")
        print("     （Radar 不在本機預設位址時，先設定環境變數 RADAR_API_URL；需要 Token 時設定 RADAR_API_TOKEN）")
        print("  2. 選用：註冊 MCP Server，讓 Agent 以工具方式查詢：")
    script = skill_dir / "scripts" / "radar_mcp.py"
    clients = [args.print_mcp] if args.print_mcp else (
        ["claude"] if args.target == "claude" else ["codex"] if args.target == "agents" else ["copilot-cli"])
    for client in clients:
        print("\n" + mcp_settings(client, script, args.url))
    return 0


if __name__ == "__main__":
    sys.exit(main())
