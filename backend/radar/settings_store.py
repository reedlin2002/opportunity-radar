"""User-adjustable runtime settings stored in `user_settings` (never secrets)."""

from __future__ import annotations

import copy
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from radar.models import UserSetting

DEFAULT_WEIGHTS: dict[str, float] = {
    "demand_evidence": 25,
    "problem_severity": 20,
    "market_momentum": 15,
    "competitive_gap": 15,
    "technical_feasibility": 15,
    "solo_fit": 10,
}

DEFAULTS: dict[str, Any] = {
    "llm_provider": "none",
    "llm_model": "",
    "llm_base_url": "",
    "ai_daily_budget_usd": 1.0,
    "ai_max_calls_per_day": 200,
    "ai_max_calls_per_run": 30,
    "ai_price_overrides": {},
    "scoring_weights": DEFAULT_WEIGHTS,
    "opportunity_min_mentions": 2,
    "opportunity_min_authors": 2,
    "cluster_assign_threshold": 0.62,
    "cluster_merge_threshold": 0.80,
    "report_timezone": "Asia/Taipei",
    "alert_cooldown_hours": 6,
}

VALIDATORS: dict[str, Any] = {
    "llm_provider": lambda v: v in {"none", "ollama", "anthropic", "openai", "openai_compatible", "gemini"},
    "llm_model": lambda v: isinstance(v, str) and len(v) <= 160,
    "llm_base_url": lambda v: isinstance(v, str) and (v == "" or v.startswith(("http://", "https://"))),
    "ai_daily_budget_usd": lambda v: isinstance(v, int | float) and 0 <= v <= 1000,
    "ai_max_calls_per_day": lambda v: isinstance(v, int) and 0 <= v <= 100000,
    "ai_max_calls_per_run": lambda v: isinstance(v, int) and 0 <= v <= 1000,
    "ai_price_overrides": lambda v: isinstance(v, dict),
    "scoring_weights": lambda v: isinstance(v, dict) and set(v) == set(DEFAULT_WEIGHTS)
    and all(isinstance(x, int | float) and 0 <= x <= 100 for x in v.values()) and sum(v.values()) > 0,
    "opportunity_min_mentions": lambda v: isinstance(v, int) and 2 <= v <= 50,
    "opportunity_min_authors": lambda v: isinstance(v, int) and 1 <= v <= 50,
    "cluster_assign_threshold": lambda v: isinstance(v, int | float) and 0.3 <= v <= 0.99,
    "cluster_merge_threshold": lambda v: isinstance(v, int | float) and 0.5 <= v <= 0.99,
    "report_timezone": lambda v: isinstance(v, str) and 0 < len(v) <= 64,
    "alert_cooldown_hours": lambda v: isinstance(v, int) and 0 <= v <= 168,
}


class SettingsError(ValueError):
    pass


def get_all(session: Session) -> dict[str, Any]:
    values = copy.deepcopy(DEFAULTS)
    for row in session.scalars(select(UserSetting)):
        if row.key in values:
            values[row.key] = row.value
    return values


def get(session: Session, key: str) -> Any:
    row = session.get(UserSetting, key)
    return row.value if row is not None else copy.deepcopy(DEFAULTS[key])


def update(session: Session, changes: dict[str, Any]) -> dict[str, Any]:
    for key, value in changes.items():
        if key not in DEFAULTS:
            raise SettingsError(f"未知的設定：{key}")
        if not VALIDATORS[key](value):
            raise SettingsError(f"設定值不正確：{key}")
        stmt = insert(UserSetting).values(key=key, value=value)
        session.execute(stmt.on_conflict_do_update(index_elements=[UserSetting.key], set_={"value": value}))
    session.flush()
    return get_all(session)
