"""Source catalog: every evaluated source with its policy facts (docs/DATA_SOURCES.md is the narrative).

Only `status == "active"` sources have adapters and become `data_sources` rows with schedules. The others are
shown in the UI so users can see why they are manual-only or unavailable.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from radar.sources.arxiv import DEFAULT_CONFIG as ARXIV_CONFIG
from radar.sources.arxiv import ArxivAdapter
from radar.sources.base import SourceAdapter
from radar.sources.github import DEFAULT_CONFIG as GITHUB_CONFIG
from radar.sources.github import GitHubAdapter
from radar.sources.hackernews import DEFAULT_CONFIG as HN_CONFIG
from radar.sources.hackernews import HackerNewsAdapter
from radar.sources.huggingface import DEFAULT_CONFIG as HF_CONFIG
from radar.sources.huggingface import HuggingFaceAdapter
from radar.sources.rss import RssAdapter

VERIFIED_AT = "2026-12-05"


@dataclass(frozen=True)
class SourceSpec:
    key: str
    name: str
    kind: str  # api | rss | manual
    region: str
    status: str  # active | manual | unavailable
    homepage: str
    docs_url: str | None
    auth: str  # none | optional | required
    auth_env: str | None
    rate_limit: str
    terms: str
    terms_url: str | None
    storage: str
    default_enabled: bool = True
    interval_minutes: int = 360
    default_config: dict[str, Any] = field(default_factory=dict)
    factory: Callable[[], SourceAdapter] | None = None

    def policy(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "homepage": self.homepage,
            "docs_url": self.docs_url,
            "auth": self.auth,
            "auth_env": self.auth_env,
            "rate_limit": self.rate_limit,
            "terms": self.terms,
            "terms_url": self.terms_url,
            "storage": self.storage,
            "verified_at": VERIFIED_AT,
        }


CATALOG: list[SourceSpec] = [
    SourceSpec(
        key="hackernews",
        name="Hacker News",
        kind="api",
        region="global",
        status="active",
        homepage="https://news.ycombinator.com",
        docs_url="https://github.com/HackerNews/API",
        auth="none",
        auth_env=None,
        rate_limit="官方 API 目前無限制；本系統每秒最多 4 次。Algolia 搜尋同樣自我限速。",
        terms="HN 官方提供的公開 API。內容版權屬原作者。",
        terms_url="https://news.ycombinator.com/legal",
        storage="標題、內文前 2,000 字、作者代稱、時間、分數與留言數。",
        default_config=HN_CONFIG,
        factory=HackerNewsAdapter,
    ),
    SourceSpec(
        key="github",
        name="GitHub Issues 與 Repositories",
        kind="api",
        region="global",
        status="active",
        homepage="https://github.com",
        docs_url="https://docs.github.com/en/rest/search/search",
        auth="optional",
        auth_env="GITHUB_TOKEN",
        rate_limit="Search API 未認證每分鐘 10 次，有 Token 每分鐘 30 次；依回應標頭退避。",
        terms="遵守 GitHub API Terms 與 Acceptable Use Policies。",
        terms_url="https://docs.github.com/en/site-policy/github-terms/github-terms-of-service",
        storage="Issue 與 Repo 中繼資料、內文前 2,000 字。",
        default_config=GITHUB_CONFIG,
        factory=GitHubAdapter,
    ),
    SourceSpec(
        key="huggingface",
        name="Hugging Face Hub",
        kind="api",
        region="global",
        status="active",
        homepage="https://huggingface.co",
        docs_url="https://huggingface.co/docs/hub/api",
        auth="optional",
        auth_env="HF_TOKEN",
        rate_limit="Hub 有 Rate Limit；本系統每次同步 1 次請求。",
        terms="模型授權依各 Model Card 標示，於技術雷達顯示。",
        terms_url="https://huggingface.co/terms-of-service",
        storage="模型 ID、任務、框架、授權標籤、按讚與下載數。",
        default_config=HF_CONFIG,
        factory=HuggingFaceAdapter,
    ),
    SourceSpec(
        key="arxiv",
        name="arXiv",
        kind="api",
        region="global",
        status="active",
        homepage="https://arxiv.org",
        docs_url="https://info.arxiv.org/help/api/",
        auth="none",
        auth_env=None,
        rate_limit="官方要求每 3 秒最多 1 次、單一連線。",
        terms="中繼資料（含摘要）依 CC0 1.0 可自由使用；不下載 PDF。",
        terms_url="https://info.arxiv.org/help/api/tou.html",
        storage="標題、作者、分類、摘要。",
        interval_minutes=720,
        default_config=ARXIV_CONFIG,
        factory=ArxivAdapter,
    ),
    SourceSpec(
        key="rss:ithome",
        name="iThome 新聞",
        kind="rss",
        region="taiwan",
        status="active",
        homepage="https://www.ithome.com.tw",
        docs_url="https://www.ithome.com.tw/rss",
        auth="none",
        auth_env=None,
        rate_limit="每 6 小時讀取一次 RSS。",
        terms="robots.txt 宣告 Content-Signal: search=yes, ai-input=yes, ai-train=no；只做分析不訓練模型。",
        terms_url="https://www.ithome.com.tw/robots.txt",
        storage="標題、連結、RSS 摘要（不存全文）。",
        default_config={"feed_url": "https://www.ithome.com.tw/rss", "region": "taiwan", "language": "zh-TW",
                        "max_items": 40},
        factory=lambda: RssAdapter("rss:ithome"),
    ),
    SourceSpec(
        key="manual",
        name="手動匯入",
        kind="manual",
        region="global",
        status="manual",
        homepage="",
        docs_url=None,
        auth="none",
        auth_env=None,
        rate_limit="使用者觸發。",
        terms="使用者自行確認匯入內容的使用權利；保留匯入批次與原始網址。",
        terms_url=None,
        storage="使用者提供的文字與網址。",
        default_enabled=True,
        interval_minutes=0,
    ),
    # --- evaluated, not automatically collected -----------------------------------------------------------
    SourceSpec(
        key="ycombinator",
        name="Y Combinator RFS 與 Startup Directory",
        kind="manual",
        region="global",
        status="manual",
        homepage="https://www.ycombinator.com/rfs",
        docs_url=None,
        auth="none",
        auth_env=None,
        rate_limit="—",
        terms="網站條款禁止 data mining、robots、scraping。請手動貼上 Markdown 或匯入 CSV；YC 新創發表另由 HN 的 Launch HN 合法取得。",
        terms_url="https://www.ycombinator.com/legal",
        storage="僅限使用者手動匯入的內容。",
        default_enabled=False,
    ),
    SourceSpec(
        key="producthunt",
        name="Product Hunt",
        kind="api",
        region="global",
        status="unavailable",
        homepage="https://www.producthunt.com",
        docs_url="https://www.producthunt.com/v2/docs",
        auth="required",
        auth_env="PRODUCTHUNT_TOKEN",
        rate_limit="依 Product Hunt 公平使用政策。",
        terms="API 預設不得用於商業用途，需另向 Product Hunt 申請。尚未實作。",
        terms_url="https://www.producthunt.com/v2/docs",
        storage="—",
        default_enabled=False,
    ),
    SourceSpec(
        key="reddit",
        name="Reddit",
        kind="api",
        region="global",
        status="unavailable",
        homepage="https://www.reddit.com",
        docs_url="https://www.reddit.com/dev/api/",
        auth="required",
        auth_env="REDDIT_CLIENT_ID",
        rate_limit="核准的免費額度每個 OAuth client 每分鐘 100 次。",
        terms="需 OAuth 與核准；商業用途需另簽協議。尚未實作。",
        terms_url="https://support.reddithelp.com/hc/en-us/articles/16160319875092-Reddit-Data-API-Wiki",
        storage="—",
        default_enabled=False,
    ),
    SourceSpec(
        key="google-trends",
        name="Google Trends",
        kind="manual",
        region="global",
        status="unavailable",
        homepage="https://trends.google.com",
        docs_url="https://developers.google.com/search/apis/trends",
        auth="required",
        auth_env=None,
        rate_limit="—",
        terms="官方 Trends API 仍為 alpha，僅限核准測試者；不使用非官方爬取套件。",
        terms_url="https://developers.google.com/search/apis/trends",
        storage="—",
        default_enabled=False,
    ),
    SourceSpec(
        key="findit",
        name="FINDIT 台灣新創資訊平台",
        kind="manual",
        region="taiwan",
        status="manual",
        homepage="https://findit.sme.gov.tw",
        docs_url=None,
        auth="none",
        auth_env=None,
        rate_limit="—",
        terms="無公開 API。請手動匯入報告摘要或新創名單。",
        terms_url=None,
        storage="僅限使用者手動匯入的內容。",
        default_enabled=False,
    ),
    SourceSpec(
        key="startupisland",
        name="Startup Island TAIWAN",
        kind="manual",
        region="taiwan",
        status="manual",
        homepage="https://www.startupisland.tw",
        docs_url=None,
        auth="none",
        auth_env=None,
        rate_limit="—",
        terms="無公開 API；驗證當下連線失敗。請手動匯入。",
        terms_url=None,
        storage="僅限使用者手動匯入的內容。",
        default_enabled=False,
    ),
    SourceSpec(
        key="pcc",
        name="政府電子採購網",
        kind="manual",
        region="taiwan",
        status="manual",
        homepage="https://web.pcc.gov.tw",
        docs_url=None,
        auth="none",
        auth_env=None,
        rate_limit="—",
        terms="無公開 API，網站有存取防護，不得繞過。可手動匯入標案資訊。",
        terms_url=None,
        storage="僅限使用者手動匯入的內容。",
        default_enabled=False,
    ),
    SourceSpec(
        key="datagovtw",
        name="政府資料開放平臺",
        kind="api",
        region="taiwan",
        status="unavailable",
        homepage="https://data.gov.tw",
        docs_url="https://data.gov.tw/",
        auth="none",
        auth_env=None,
        rate_limit="—",
        terms="政府資料開放授權條款。API 端點格式待確認（P1）。",
        terms_url="https://data.gov.tw/license",
        storage="—",
        default_enabled=False,
    ),
    SourceSpec(
        key="aif",
        name="人工智慧科技基金會",
        kind="manual",
        region="taiwan",
        status="manual",
        homepage="https://aif.tw",
        docs_url=None,
        auth="none",
        auth_env=None,
        rate_limit="—",
        terms="robots.txt 全部允許，但未提供 RSS。請以 URL 或 Markdown 匯入。",
        terms_url="https://aif.tw/robots.txt",
        storage="僅限使用者手動匯入的內容。",
        default_enabled=False,
    ),
]

SPECS = {spec.key: spec for spec in CATALOG}


def collectable_specs() -> list[SourceSpec]:
    return [s for s in CATALOG if s.status == "active"]


def adapter_for(source_key: str, kind: str | None = None) -> SourceAdapter:
    spec = SPECS.get(source_key)
    if spec and spec.factory:
        return spec.factory()
    if (kind == "rss") or source_key.startswith("rss:"):
        return RssAdapter(source_key)
    raise KeyError(f"No adapter for source '{source_key}'")
