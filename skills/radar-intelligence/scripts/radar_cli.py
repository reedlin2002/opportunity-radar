#!/usr/bin/env python3
"""Query Radar's market intelligence from the command line (read-only).

    python radar_cli.py status
    python radar_cli.py opportunities --q "edge ai" --min-confidence medium
    python radar_cli.py opportunity 30
    python radar_cli.py evidence 30 --kind demand
    python radar_cli.py pain-points --q "too expensive" --min-sources 2
    python radar_cli.py trends --days 14
    python radar_cli.py brief 30 > brief.md

Output is compact Markdown that names every source; add --json for the raw API response.
Environment: RADAR_API_URL (default http://127.0.0.1:8000), RADAR_API_TOKEN, RADAR_TIMEOUT.

Exit codes: 0 ok, 2 usage, 3 Radar unreachable or timed out, 4 token missing or wrong, 5 not found,
6 rate limited, 7 bad parameters, 8 server error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from radar_client import TOOLS_BY_NAME, VERSION, RadarClient, RadarError, render  # noqa: E402

COMMANDS = {  # CLI command -> tool name (short, memorable names for agents typing commands)
    "status": "get_source_status",
    "capabilities": "get_capabilities",
    "opportunities": "search_opportunities",
    "opportunity": "get_opportunity_details",
    "evidence": "get_opportunity_evidence",
    "history": "get_opportunity_history",
    "brief": "get_product_brief",
    "pain-points": "search_pain_points",
    "pain-point": "get_pain_point_cluster",
    "signals": "search_signals",
    "signal": "get_signal",
    "startups": "search_startups",
    "technologies": "search_technologies",
    "trends": "get_market_trends",
}
PY_TYPES = {"integer": int, "number": float, "string": str}


def _bool(value: str) -> bool:
    if value.lower() in ("true", "1", "yes"):
        return True
    if value.lower() in ("false", "0", "no"):
        return False
    raise argparse.ArgumentTypeError("請用 true 或 false")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="radar_cli.py", description="Radar market intelligence (read-only).",
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("--version", action="version", version=f"radar-intelligence {VERSION}")
    parser.add_argument("--url", help="Radar URL（覆寫 RADAR_API_URL）")
    parser.add_argument("--timeout", type=float, help="每次請求秒數（覆寫 RADAR_TIMEOUT）")
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")
    for command, tool_name in COMMANDS.items():
        tool = TOOLS_BY_NAME[tool_name]
        p = sub.add_parser(command, help=tool.description.split("：")[0][:60], description=tool.description)
        for name, schema in tool.properties.items():
            kind = schema.get("type", "string")
            if name in tool.required:
                p.add_argument(name, type=PY_TYPES.get(kind, str), help=schema.get("description"))
                continue
            flag = "--" + name.replace("_", "-")
            dest = "date_" + name if name in ("from", "to") else name
            options: dict = {"dest": dest, "help": schema.get("description")}
            if kind == "boolean":
                options.update(type=_bool, metavar="true|false")
            else:
                options["type"] = PY_TYPES.get(kind, str)
            if "enum" in schema:
                options["choices"] = schema["enum"]
            p.add_argument(flag, **options)
        if not tool.markdown_response:
            p.add_argument("--json", action="store_true", help="輸出完整 JSON 回應")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to a legacy code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    tool = TOOLS_BY_NAME[COMMANDS[args.command]]
    params = {}
    for name in tool.properties:
        value = getattr(args, "date_" + name if name in ("from", "to") else name, None)
        if value is not None:
            params[name] = value
    try:
        client = RadarClient(base_url=args.url, timeout=args.timeout)
        result = client.call(tool.name, params)
    except RadarError as exc:
        sys.stderr.write(exc.describe() + "\n")
        return exc.exit_code
    if getattr(args, "json", False):
        sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    else:
        sys.stdout.write(render(tool.name, result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
