"""Watchlist, alerts and intelligence reports."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from radar import reports
from radar.api.serializers import alert_out, iso
from radar.db import get_db
from radar.models import Alert, Entity, Opportunity, PainPointCluster, Report, Startup, WatchItem

router = APIRouter()


class WatchIn(BaseModel):
    kind: Literal["keyword", "technology", "entity", "startup", "pain_cluster", "opportunity"]
    query: str | None = Field(default=None, max_length=200)
    target_id: int | None = None
    label: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _check(self) -> WatchIn:
        if self.kind in {"keyword", "technology"} and not (self.query or "").strip():
            raise ValueError("關鍵字與技術追蹤需要 query")
        if self.kind in {"entity", "startup", "pain_cluster", "opportunity"} and self.target_id is None:
            raise ValueError("此追蹤類型需要 target_id")
        return self


def _label_for(db: Session, body: WatchIn) -> str:
    if body.label:
        return body.label
    if body.kind in {"keyword", "technology"}:
        return (body.query or "").strip()
    model = {"entity": Entity, "startup": Startup, "pain_cluster": PainPointCluster, "opportunity": Opportunity}[body.kind]
    target = db.get(model, body.target_id)
    if target is None:
        raise HTTPException(404, "找不到要追蹤的項目")
    return str(getattr(target, "name", None) or getattr(target, "title", ""))[:200]


@router.get("/watchlist")
def list_watchlist(db: Session = Depends(get_db)) -> dict[str, Any]:
    unread = dict(db.execute(select(Alert.watch_id, func.count(Alert.id)).where(Alert.read_at.is_(None))
                             .group_by(Alert.watch_id)).tuples().all())
    items = db.scalars(select(WatchItem).order_by(WatchItem.created_at.desc())).all()
    return {"items": [{"id": w.id, "kind": w.kind, "query": w.query, "target_id": w.target_id, "label": w.label,
                       "created_at": iso(w.created_at), "last_checked_at": iso(w.last_checked_at),
                       "last_alert_at": iso(w.last_alert_at), "unread": unread.get(w.id, 0)} for w in items]}


@router.post("/watchlist", status_code=201)
def add_watch(body: WatchIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    query = (body.query or "").strip() or None
    existing = db.scalars(select(WatchItem).where(WatchItem.kind == body.kind, WatchItem.query.is_not_distinct_from(query),
                                                  WatchItem.target_id.is_not_distinct_from(body.target_id))).first()
    if existing is not None:
        return {"id": existing.id, "kind": existing.kind, "label": existing.label, "created": False}
    watch = WatchItem(kind=body.kind, query=query, target_id=body.target_id, label=_label_for(db, body),
                      last_checked_at=datetime.now(UTC))
    db.add(watch)
    db.flush()
    return {"id": watch.id, "kind": watch.kind, "label": watch.label, "created": True}


@router.delete("/watchlist/{watch_id}")
def remove_watch(watch_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    watch = db.get(WatchItem, watch_id)
    if watch is None:
        raise HTTPException(404, "找不到這個追蹤項目")
    db.delete(watch)
    return {"deleted": watch_id}


@router.get("/alerts")
def list_alerts(unread: bool = False, limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)) -> dict[str, Any]:
    query = select(Alert, WatchItem).join(WatchItem, WatchItem.id == Alert.watch_id)
    if unread:
        query = query.where(Alert.read_at.is_(None))
    rows = db.execute(query.order_by(Alert.created_at.desc()).limit(limit)).tuples().all()
    unread_count = db.scalar(select(func.count(Alert.id)).where(Alert.read_at.is_(None))) or 0
    return {"items": [alert_out(a, w) for a, w in rows], "unread": unread_count}


@router.post("/alerts/{alert_id}/read")
def read_alert(alert_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    db.execute(update(Alert).where(Alert.id == alert_id, Alert.read_at.is_(None)).values(read_at=datetime.now(UTC)))
    return {"id": alert_id, "read": True}


@router.post("/alerts/read-all")
def read_all(db: Session = Depends(get_db)) -> dict[str, Any]:
    result = db.execute(update(Alert).where(Alert.read_at.is_(None)).values(read_at=datetime.now(UTC)))
    return {"updated": result.rowcount}


def _report_out(report: Report, full: bool = False) -> dict[str, Any]:
    out = {"id": report.id, "kind": report.kind, "title": report.title, "period_start": iso(report.period_start),
           "period_end": iso(report.period_end), "generated_by": report.generated_by, "trigger": report.trigger,
           "created_at": iso(report.created_at)}
    if full:
        out["markdown"] = report.markdown
        out["data"] = report.data
    return out


@router.get("/reports")
def list_reports(kind: str | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    query = select(Report).order_by(Report.period_end.desc(), Report.id.desc()).limit(100)
    if kind:
        query = query.where(Report.kind == kind)
    return {"items": [_report_out(r) for r in db.scalars(query)]}


class ReportIn(BaseModel):
    kind: Literal["daily", "weekly", "monthly"]


@router.post("/reports/generate", status_code=201)
def generate_report(body: ReportIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    report = reports.generate_now(db, body.kind)
    return _report_out(report, full=True)


@router.get("/reports/{report_id}.md")
def export_report(report_id: int, db: Session = Depends(get_db)) -> Response:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(404, "找不到這份報告")
    filename = f"radar-{report.kind}-{report.period_start:%Y%m%d}-{report.id}.md"
    return Response(report.markdown, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=\"{filename}\""})


@router.get("/reports/{report_id}")
def get_report(report_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(404, "找不到這份報告")
    return _report_out(report, full=True)
