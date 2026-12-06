"""Record real API responses for tests (tests/fixtures/http).

Runs each adapter once with the small configs in tests/fixtures/http/configs.json against the live APIs and
stores every HTTP response body. Tests and the Playwright E2E backend replay them through
RADAR_SOURCE_FIXTURES_DIR, so they are deterministic and never hit the network.

    uv run python scripts/record_fixtures.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "http"


def main() -> None:
    configs = json.loads((FIXTURES / "configs.json").read_text(encoding="utf-8"))
    for key in configs["sources"]:
        shutil.rmtree(FIXTURES / key.replace(":", "_"), ignore_errors=True)
    os.environ["RADAR_SOURCE_RECORD_DIR"] = str(FIXTURES)
    sys.path.insert(0, str(ROOT))
    from radar.sources.registry import adapter_for

    now = datetime.fromisoformat(configs["now"]).astimezone(UTC)
    summary = {}
    for key, config in configs["sources"].items():
        adapter = adapter_for(key)
        http = adapter.make_http(config)
        result = adapter.fetch(http, {}, config, now)
        http.close()
        summary[key] = {"drafts": len(result.drafts), "requests": http.usage.requests}
    (FIXTURES / "RECORDED.json").write_text(
        json.dumps({"recorded_at": datetime.now(UTC).isoformat(), "summary": summary}, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
