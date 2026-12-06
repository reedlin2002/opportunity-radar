"""Health, overview, sources, jobs, sync, imports, settings, usage and the internal scheduler tick."""

from __future__ import annotations

import hmac
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Date, Integer, cast, func, select, text
from sqlalchemy.orm import Session

from radar import settings_store
from radar.ai.embeddings import embedder_status
from radar.ai.providers import CLAUDE_MODELS, DEFAULT_MODELS, DEFAULT_PRICES, ollama_models
from radar.ai.schemas import PAIN_CATEGORIES, SIGNAL_TYPES
from radar.ai.service import AIService
from radar.api.insights import _summaries
from radar.api.serializers import alert_out, cluster_out, iso, job_out, signal_out
from radar.api.trends import topic_trends
from radar.config import get_settings
from radar.db import get_db
from radar.jobs import queue
from radar.jobs.worker import HEARTBEAT_KEY, Worker
from radar.models import (
    AiUsage,
    Alert,
    ApiUsageDaily,
    DataSource,
    ImportBatch,
    Job,
    Opportunity,
    OpportunityEvidence,
    PainPoint,
    PainPointCluster,
    Schedule,
    Signal,
    UserSetting,
    WatchItem,
)
from radar.pipeline.scoring import DIMENSIONS
from radar.sources import manual
from radar.sources.netguard import UrlRejected
from radar.sources.registry import CATALOG, SPECS

router = APIRouter()


def _worker_state(db: Session) -> dict[str, Any]:
    row = db.get(UserSetting, HEARTBEAT_KEY)
    if row is None:
        return {"alive": False, "last_heartbeat": None}
    at = datetime.fromisoformat(row.value["at"])
    return {"alive": datetime.now(UTC) - at < timedelta(seconds=90), "last_heartbeat": row.value["at"]}


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    db.execute(text("SELECT 1"))
    values = settings_store.get_all(db)
    settings = get_settings()
    ai = AIService(db)
    return {
        "status": "ok",
        "version": settings.version,
        "database": "ok",
        "worker": _worker_state(db),
        "embedding": embedder_status(),
        "llm": {"provider": values["llm_provider"], "enabled": ai.enabled, "method": ai.method_label},
        "fixture_mode": bool(settings.source_fixtures_dir),
        "time": datetime.now(UTC).isoformat(),
    }


@router.get("/overview")
def overview(db: Session = Depends(get_db)) -> dict[str, Any]:
    tz = ZoneInfo(settings_store.get(db, "report_timezone") or "Asia/Taipei")
    now = datetime.now(UTC)
    midnight = now.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    week = now - timedelta(days=7)
    live = Signal.duplicate_of_id.is_(None)

    def count(*conditions: Any) -> int:
        return int(db.scalar(select(func.count(Signal.id)).where(live, *conditions)) or 0)

    sources = db.scalars(select(DataSource).order_by(DataSource.id)).all()
    top_opps = db.scalars(select(Opportunity).order_by(Opportunity.score_total.desc().nullslast(),
                                                       Opportunity.demand_count.desc()).limit(5)).all()
    new_clusters = db.scalars(
        select(PainPointCluster).where(PainPointCluster.status == "active", PainPointCluster.mention_count >= 2,
                                       PainPointCluster.last_seen_at >= now - timedelta(days=14))
        .order_by(PainPointCluster.created_at.desc(), PainPointCluster.mention_count.desc()).limit(6)).all()
    opp_by_cluster = {o.cluster_id: o.id for o in db.scalars(select(Opportunity).where(
        Opportunity.cluster_id.in_([c.id for c in new_clusters])))} if new_clusters else {}

    def recent(types: set[str] | None = None, region: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
        query = select(Signal, DataSource).join(DataSource, DataSource.id == Signal.source_id).where(live)
        if types:
            query = query.where(Signal.signal_type.in_(types))
        if region:
            query = query.where(Signal.region == region)
        rows = db.execute(query.order_by(func.coalesce(Signal.published_at, Signal.fetched_at).desc()).limit(limit)).tuples()
        return [signal_out(s, src) for s, src in rows]

    # Topic growth: last 7 days vs the 7 days before (by publication time).
    trending = [{"topic": t["topic"], "last_7d": t["current"], "previous_7d": t["previous"], "change": t["change"]}
                for t in topic_trends(db, now, days=7)]

    volume_rows = db.execute(
        select(cast(func.timezone(tz.key, Signal.created_at), Date).label("day"), DataSource.key, func.count(Signal.id))
        .join(DataSource, DataSource.id == Signal.source_id)
        .where(live, Signal.created_at >= now - timedelta(days=30)).group_by("day", DataSource.key).order_by("day")
    ).all()
    alerts = db.execute(select(Alert, WatchItem).join(WatchItem, WatchItem.id == Alert.watch_id)
                        .order_by(Alert.created_at.desc()).limit(5)).tuples().all()
    last_fetch = db.scalar(select(func.max(Signal.fetched_at)))
    return {
        "generated_at": now.isoformat(),
        "last_updated": iso(last_fetch),
        "counts": {
            "signals_total": count(),
            "signals_today": count(Signal.created_at >= midnight),
            "signals_7d": count(Signal.created_at >= week),
            "pain_points_7d": int(db.scalar(select(func.count(PainPoint.id)).where(PainPoint.created_at >= week)) or 0),
            "clusters": int(db.scalar(select(func.count(PainPointCluster.id)).where(
                PainPointCluster.status == "active", PainPointCluster.mention_count >= 2)) or 0),
            "opportunities": int(db.scalar(select(func.count(Opportunity.id))) or 0),
            "opportunities_updated_7d": int(db.scalar(select(func.count(func.distinct(OpportunityEvidence.opportunity_id)))
                                                      .where(OpportunityEvidence.added_at >= week)) or 0),
            "taiwan_7d": count(Signal.region == "taiwan", Signal.created_at >= week),
        },
        "sources": [{"key": s.key, "name": s.name, "health": s.health if s.enabled else "disabled", "enabled": s.enabled,
                     "last_success_at": iso(s.last_success_at), "last_error": s.last_error} for s in sources
                    if s.kind != "manual"],
        "top_opportunities": _summaries(db, list(top_opps)),
        "new_pain_points": [cluster_out(c, opp_by_cluster.get(c.id)) for c in new_clusters],
        "startups": recent({"startup_launch", "funding"}),
        "technology": recent({"technology_release", "open_source_project", "research_paper"}),
        "taiwan": recent(region="taiwan"),
        "watch_updates": [alert_out(a, w) for a, w in alerts],
        "trending_topics": trending,
        "volume": [{"day": d.isoformat(), "source": k, "count": n} for d, k, n in volume_rows],
    }


# ---------------------------------------------------------------------------------------------------------
# Sources, jobs and sync
# ---------------------------------------------------------------------------------------------------------


def _source_out(db: Session, source: DataSource, schedules: dict[str, Schedule]) -> dict[str, Any]:
    spec = SPECS.get(source.key)
    signals = db.scalar(select(func.count(Signal.id)).where(Signal.source_id == source.id)) or 0
    last_job = db.scalars(select(Job).where(Job.source_key == source.key).order_by(Job.id.desc()).limit(1)).first()
    schedule = schedules.get(f"collect:{source.key}")
    secrets = get_settings().configured_secrets()
    auth_env = spec.auth_env if spec else None
    return {
        "key": source.key, "name": source.name, "kind": source.kind, "region": source.region, "enabled": source.enabled,
        "health": source.health if source.enabled else "disabled", "consecutive_failures": source.consecutive_failures,
        "last_success_at": iso(source.last_success_at), "last_error_at": iso(source.last_error_at),
        "last_error": source.last_error, "signals": signals, "config": source.config or {}, "cursor": source.cursor or {},
        "interval_minutes": schedule.interval_minutes if schedule else None,
        "next_run_at": iso(schedule.next_run_at) if schedule else None,
        "last_job": job_out(last_job) if last_job else None,
        "policy": spec.policy() if spec else None,
        "token_configured": {"GITHUB_TOKEN": secrets["github"], "HF_TOKEN": secrets["huggingface"]}.get(auth_env or "")
        if auth_env else None,
    }


@router.get("/sources")
def list_sources(db: Session = Depends(get_db)) -> dict[str, Any]:
    schedules = {s.key: s for s in db.scalars(select(Schedule))}
    sources = db.scalars(select(DataSource).order_by(DataSource.id)).all()
    present = {s.key for s in sources}
    catalog = [{"key": spec.key, "name": spec.name, "kind": spec.kind, "region": spec.region, **spec.policy()}
               for spec in CATALOG if spec.key not in present]
    return {"sources": [_source_out(db, s, schedules) for s in sources], "catalog": catalog,
            "fixture_mode": bool(get_settings().source_fixtures_dir)}


class SourcePatch(BaseModel):
    enabled: bool | None = None
    interval_minutes: int | None = Field(default=None, ge=15, le=10080)


@router.patch("/sources/{key}")
def update_source(key: str, body: SourcePatch, db: Session = Depends(get_db)) -> dict[str, Any]:
    source = db.scalars(select(DataSource).where(DataSource.key == key)).first()
    if source is None:
        raise HTTPException(404, "找不到這個資料來源")
    if body.enabled is not None:
        source.enabled = body.enabled
        source.health = "unknown" if body.enabled else "disabled"
    schedule = db.get(Schedule, f"collect:{key}")
    if body.interval_minutes is not None and schedule is not None:
        schedule.interval_minutes = body.interval_minutes
        schedule.next_run_at = datetime.now(UTC) + timedelta(minutes=body.interval_minutes)
    db.flush()
    return _source_out(db, source, {s.key: s for s in db.scalars(select(Schedule))})


def _enqueue_collect(db: Session, source: DataSource) -> dict[str, Any]:
    if source.kind == "manual":
        raise HTTPException(400, "手動匯入來源沒有自動同步，請使用匯入功能。")
    if not source.enabled:
        raise HTTPException(409, f"{source.name} 已停用，請先啟用再同步。")
    job, created = queue.enqueue(db, "collect", source.key, trigger="manual")
    return {"job": job_out(job), "created": created}


@router.post("/sources/{key}/sync", status_code=202)
def sync_source(key: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    source = db.scalars(select(DataSource).where(DataSource.key == key)).first()
    if source is None:
        raise HTTPException(404, "找不到這個資料來源")
    return _enqueue_collect(db, source)


@router.post("/sync", status_code=202)
def sync_all(db: Session = Depends(get_db)) -> dict[str, Any]:
    results = []
    for source in db.scalars(select(DataSource).where(DataSource.enabled.is_(True), DataSource.kind != "manual")):
        results.append({"source": source.key, **_enqueue_collect(db, source)})
    return {"jobs": results, "worker": _worker_state(db)}


@router.get("/jobs")
def list_jobs(status: str | None = None, job_type: str | None = None, source: str | None = None,
              limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)) -> dict[str, Any]:
    query = select(Job).order_by(Job.id.desc()).limit(limit)
    if status:
        query = query.where(Job.status == status)
    if job_type:
        query = query.where(Job.job_type == job_type)
    if source:
        query = query.where(Job.source_key == source)
    active = db.scalar(select(func.count(Job.id)).where(Job.status.in_(queue.ACTIVE))) or 0
    return {"items": [job_out(j) for j in db.scalars(query)], "active": active, "worker": _worker_state(db)}


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    if not queue.cancel(db, job_id):
        raise HTTPException(409, "只能取消尚未開始的工作。")
    return {"id": job_id, "status": "cancelled"}


class JobIn(BaseModel):
    job_type: Literal["process", "analyze", "report"]
    kind: Literal["daily", "weekly", "monthly", "due"] | None = None


@router.post("/jobs", status_code=202)
def create_job(body: JobIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    params = {"kind": body.kind or "due"} if body.job_type == "report" else None
    job, created = queue.enqueue(db, body.job_type, params=params, trigger="manual")
    return {"job": job_out(job), "created": created}


# ---------------------------------------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------------------------------------


class MarkdownImport(BaseModel):
    markdown: str = Field(min_length=1, max_length=200_000)
    label: str = Field(default="Markdown 匯入", max_length=200)
    original_url: str | None = Field(default=None, max_length=2000)
    note: str | None = Field(default=None, max_length=2000)
    region: Literal["global", "taiwan"] = "global"


class UrlImport(BaseModel):
    url: str = Field(min_length=8, max_length=2000)
    note: str | None = Field(default=None, max_length=2000)
    region: Literal["global", "taiwan"] = "global"


class StartupImport(BaseModel):
    content: str = Field(min_length=1, max_length=5_000_000)
    format: Literal["csv", "json"] = "csv"
    label: str = Field(default="新創名單匯入", max_length=200)
    original_url: str | None = Field(default=None, max_length=2000)
    note: str | None = Field(default=None, max_length=2000)


def _import_response(db: Session, result: manual.ImportResult) -> dict[str, Any]:
    job, _ = queue.enqueue(db, "process", trigger="manual")
    return {"batch_id": result.batch_id, "stats": result.stats.as_dict(), "errors": result.errors, "job": job_out(job)}


@router.post("/imports/markdown", status_code=201)
def import_markdown(body: MarkdownImport, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        result = manual.import_markdown(db, body.markdown, body.label, body.original_url, body.note, body.region)
    except manual.ImportError_ as exc:
        raise HTTPException(400, str(exc)) from exc
    return _import_response(db, result)


@router.post("/imports/url", status_code=201)
def import_url(body: UrlImport, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        result = manual.import_url(db, body.url, body.note, body.region)
    except (UrlRejected, manual.ImportError_) as exc:
        raise HTTPException(400, str(exc)) from exc
    return _import_response(db, result)


@router.post("/imports/startups", status_code=201)
def import_startups(body: StartupImport, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        result = manual.import_startups(db, body.content, body.format, body.label, body.original_url, body.note)
    except (manual.ImportError_, ValueError) as exc:
        raise HTTPException(400, f"無法解析：{exc}") from exc
    return _import_response(db, result)


@router.get("/imports")
def list_imports(db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"items": [{"id": b.id, "kind": b.kind, "label": b.label, "original_url": b.original_url, "note": b.note,
                       "item_count": b.item_count, "created_at": iso(b.created_at)}
                      for b in db.scalars(select(ImportBatch).order_by(ImportBatch.id.desc()).limit(50))]}


# ---------------------------------------------------------------------------------------------------------
# Settings and usage
# ---------------------------------------------------------------------------------------------------------


@router.get("/settings")
def get_settings_view(db: Session = Depends(get_db)) -> dict[str, Any]:
    settings = get_settings()
    values = settings_store.get_all(db)
    base_url = values["llm_base_url"] or settings.ollama_base_url
    return {
        "values": values,
        "defaults": settings_store.DEFAULTS,
        "secrets_configured": settings.configured_secrets(),
        "providers": [
            {"key": "none", "label": "不使用 LLM（規則模式）", "needs": None},
            {"key": "ollama", "label": "Ollama（本機）", "needs": "OLLAMA_BASE_URL"},
            {"key": "anthropic", "label": "Claude API", "needs": "ANTHROPIC_API_KEY"},
            {"key": "openai", "label": "OpenAI API", "needs": "OPENAI_API_KEY"},
            {"key": "openai_compatible", "label": "OpenAI 相容端點", "needs": "llm_base_url"},
            {"key": "gemini", "label": "Gemini API", "needs": "GEMINI_API_KEY"},
        ],
        "models": {"anthropic": CLAUDE_MODELS,
                   "ollama": ollama_models(base_url) if values["llm_provider"] == "ollama" else []},
        "default_models": DEFAULT_MODELS,
        "default_prices": DEFAULT_PRICES,
        "embedding": {"provider": settings.embedding_provider, "model": settings.embedding_model, **embedder_status()},
        "scoring_dimensions": DIMENSIONS,
        "signal_types": SIGNAL_TYPES,
        "pain_categories": PAIN_CATEGORIES,
        "schedules": [{"key": s.key, "job_type": s.job_type, "source_key": s.source_key,
                       "interval_minutes": s.interval_minutes, "enabled": s.enabled, "next_run_at": iso(s.next_run_at)}
                      for s in db.scalars(select(Schedule).order_by(Schedule.key))],
    }


class SettingsIn(BaseModel):
    changes: dict[str, Any]


@router.put("/settings")
def put_settings(body: SettingsIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        settings_store.update(db, body.changes)
    except settings_store.SettingsError as exc:
        raise HTTPException(400, str(exc)) from exc
    if "scoring_weights" in body.changes:
        queue.enqueue(db, "analyze", trigger="manual")
    return get_settings_view(db)


class ScheduleIn(BaseModel):
    interval_minutes: int = Field(ge=15, le=10080)
    enabled: bool = True


@router.put("/schedules/{key}")
def put_schedule(key: str, body: ScheduleIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    schedule = db.get(Schedule, key)
    if schedule is None:
        raise HTTPException(404, "找不到這個排程")
    schedule.interval_minutes, schedule.enabled = body.interval_minutes, body.enabled
    schedule.next_run_at = datetime.now(UTC) + timedelta(minutes=body.interval_minutes)
    return {"key": key, "interval_minutes": schedule.interval_minutes, "enabled": schedule.enabled,
            "next_run_at": iso(schedule.next_run_at)}


@router.get("/usage")
def usage(db: Session = Depends(get_db)) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(days=14)
    api_rows = db.scalars(select(ApiUsageDaily).where(ApiUsageDaily.day >= since.date())
                          .order_by(ApiUsageDaily.day.desc())).all()
    ai_rows = db.execute(
        select(cast(AiUsage.created_at, Date).label("day"), AiUsage.provider, AiUsage.model,
               func.count(AiUsage.id), func.sum(AiUsage.input_tokens), func.sum(AiUsage.output_tokens),
               func.sum(AiUsage.cost_usd), func.sum(cast(~AiUsage.ok, Integer)))
        .where(AiUsage.created_at >= since).group_by("day", AiUsage.provider, AiUsage.model).order_by(text("day DESC"))
    ).all()
    return {
        "api": [{"day": r.day.isoformat(), "source": r.source_key, "requests": r.requests, "errors": r.errors,
                 "rate_limited": r.rate_limited, "last_remaining": r.last_remaining} for r in api_rows],
        "ai": [{"day": d.isoformat(), "provider": p, "model": m, "calls": c, "input_tokens": int(i or 0),
                "output_tokens": int(o or 0), "cost_usd": round(float(cost or 0), 6), "failed": int(f or 0)}
               for d, p, m, c, i, o, cost, f in ai_rows],
        "budget": AIService(db).budget_state(),
    }


@router.get("/integrations")
def integrations() -> dict[str, Any]:
    """How AI agents can reach this Radar (for the Agent integration page). Reports whether tokens are set, never them."""
    from radar.api.agent import API_VERSION, ENDPOINTS, MAX_PAGE_SIZE

    settings = get_settings()
    tokens = settings.agent_tokens()
    return {
        "agent_api": {
            "base_path": "/api/agent/v1", "version": API_VERSION, "read_only": True,
            "auth": "bearer" if tokens else "none", "token_count": len(tokens),
            "production_locked": settings.env == "production" and not tokens,
            "rate_limit_per_minute": settings.agent_rate_limit_per_minute, "max_page_size": MAX_PAGE_SIZE,
            "statement_timeout_ms": settings.agent_statement_timeout_ms, "agent_only": settings.agent_only,
        },
        "tools": [{"route": route, "tool": tool, "description": description} for route, tool, description in ENDPOINTS],
        "skill": {"name": "radar-intelligence", "version": "1.0.0", "path": "skills/radar-intelligence"},
        "env": settings.env,
    }


@router.post("/internal/tick")
def internal_tick(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> dict[str, Any]:
    """For Cloud Scheduler when no long-running worker exists. Requires RADAR_INTERNAL_TOKEN."""
    token = get_settings().internal_token
    if token is None:
        raise HTTPException(404, "Not found")
    expected = f"Bearer {token.get_secret_value()}"
    if not hmac.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(401, "Unauthorized")
    db.close()
    worker = Worker(worker_id="tick")
    worker.bootstrap()
    ran = worker.drain(max_jobs=20, time_budget_s=45, run_scheduler=True)
    return {"jobs_run": ran}
