"""Intelligence reports (daily/weekly/monthly) and the Markdown Product Brief export.

Reports are assembled from database rows only; every bullet links to its source.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from radar import settings_store
from radar.ai.schemas import PAIN_CATEGORIES, SIGNAL_TYPES
from radar.models import (
    Alert,
    DataSource,
    Job,
    Opportunity,
    OpportunityEvidence,
    OpportunityScore,
    PainPoint,
    PainPointCluster,
    Report,
    ResearchNote,
    Signal,
)
from radar.pipeline.scoring import DIMENSIONS

KIND_LABEL = {"daily": "每日情報", "weekly": "每週情報", "monthly": "每月市場回顧"}
CONFIDENCE_LABEL = {"high": "高", "medium": "中", "low": "低", "insufficient": "證據不足"}
ASSESSMENT_LABEL = {
    "solo_fit": "適合單人開發", "capital_need": "資金需求", "special_data": "需要特殊資料",
    "data_restrictions": "資料取得限制", "edge_ai": "可用 Edge AI", "open_models": "可用開源模型",
    "long_term_maintenance": "長期維護價值", "social_value": "社會或公益價值",
}
VALUE_LABEL = {"yes": "是", "no": "否", "unknown": "未知", "low": "低", "high": "高", "draft": "草案"}


def _md(text: str | None) -> str:
    return (text or "").replace("[", "［").replace("]", "］").replace("\n", " ").strip()


def _link(title: str, url: str | None) -> str:
    return f"[{_md(title)[:140]}]({url})" if url else _md(title)[:140]


def _tz(session: Session) -> ZoneInfo:
    try:
        return ZoneInfo(settings_store.get(session, "report_timezone"))
    except Exception:  # noqa: BLE001 - invalid timezone setting falls back to UTC
        return ZoneInfo("UTC")


def last_complete_period(kind: str, now: datetime, tz: ZoneInfo) -> tuple[datetime, datetime]:
    local = now.astimezone(tz)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    if kind == "daily":
        start, end = midnight - timedelta(days=1), midnight
    elif kind == "weekly":
        this_monday = midnight - timedelta(days=midnight.weekday())
        start, end = this_monday - timedelta(days=7), this_monday
    else:
        first = midnight.replace(day=1)
        start, end = (first - timedelta(days=1)).replace(day=1), first
    return start.astimezone(UTC), end.astimezone(UTC)


def _top_signals(session: Session, start: datetime, end: datetime, types: set[str] | None = None,
                 region: str | None = None, limit: int = 8) -> list[tuple[Signal, str]]:
    query = (select(Signal, DataSource.key).join(DataSource, DataSource.id == Signal.source_id)
             .where(Signal.created_at >= start, Signal.created_at < end, Signal.duplicate_of_id.is_(None)))
    if types:
        query = query.where(Signal.signal_type.in_(types))
    if region:
        query = query.where(Signal.region == region)
    rows = session.execute(query.limit(400)).tuples().all()

    def weight(row: tuple[Signal, str]) -> float:
        m = row[0].metrics or {}
        return float(m.get("points", 0)) + m.get("comments", 0) + m.get("reactions", 0) + m.get("stars", 0) \
            + m.get("likes", 0) + m.get("trending", 0)

    return sorted(rows, key=weight, reverse=True)[:limit]


def build_report(session: Session, kind: str, start: datetime, end: datetime) -> tuple[str, str, dict[str, Any]]:
    tz = _tz(session)
    label = KIND_LABEL[kind]
    period = f"{start.astimezone(tz):%Y-%m-%d %H:%M} – {end.astimezone(tz):%Y-%m-%d %H:%M}"
    title = f"{label}：{start.astimezone(tz):%Y-%m-%d}" + (f" 至 {(end - timedelta(seconds=1)).astimezone(tz):%Y-%m-%d}"
                                                          if kind != "daily" else "")
    signals = session.execute(select(Signal.signal_type, Signal.region, func.count(Signal.id))
                              .where(Signal.created_at >= start, Signal.created_at < end,
                                     Signal.duplicate_of_id.is_(None))
                              .group_by(Signal.signal_type, Signal.region)).all()
    by_type: Counter[str] = Counter()
    by_region: Counter[str] = Counter()
    for signal_type, region, count in signals:
        by_type[signal_type] += count
        by_region[region] += count
    total = sum(by_type.values())
    data: dict[str, Any] = {"by_type": dict(by_type), "by_region": dict(by_region), "sections": {}}
    lines = [f"# {title}", "", f"> 期間：{period}（{tz.key}）。由 Radar 依資料庫內容自動產生，每一項都附原始來源。",
             "> 分數只代表研究優先順序，不代表商業成功機率。", ""]

    lines += ["## 摘要", ""]
    if total == 0:
        lines.append("本期沒有新蒐集的市場訊號。")
    else:
        type_text = "、".join(f"{SIGNAL_TYPES.get(t, t)} {n}" for t, n in by_type.most_common())
        lines.append(f"- 新訊號 {total} 則：{type_text}")
        if by_region.get("taiwan"):
            lines.append(f"- 台灣相關 {by_region['taiwan']} 則")
    new_clusters = session.scalar(select(func.count(PainPointCluster.id)).where(
        PainPointCluster.created_at >= start, PainPointCluster.created_at < end)) or 0
    new_opps = session.scalars(select(Opportunity).where(Opportunity.created_at >= start,
                                                         Opportunity.created_at < end)).all()
    lines.append(f"- 新痛點群組 {new_clusters} 個、新產品機會 {len(new_opps)} 個")
    lines.append("")

    # Opportunities with new evidence in the period
    opp_ids = [row[0] for row in session.execute(
        select(OpportunityEvidence.opportunity_id).where(OpportunityEvidence.added_at >= start,
                                                         OpportunityEvidence.added_at < end).distinct())]
    opps = session.scalars(select(Opportunity).where(Opportunity.id.in_(opp_ids))
                           .order_by(Opportunity.score_total.desc().nullslast()).limit(5)).all() if opp_ids else []
    lines += ["## 值得關注的產品機會", ""]
    if not opps:
        lines.append("本期沒有機會取得新證據。")
    for opp in opps:
        score = "證據不足" if opp.score_total is None else f"{opp.score_total:.0f}"
        lines.append(f"### {_md(opp.name)[:120]}")
        lines.append(f"分數 {score}（證據可信度：{CONFIDENCE_LABEL.get(opp.evidence_confidence, '—')}），"
                     f"需求證據 {opp.demand_count} 則。{_md(opp.summary)}")
        quotes = session.execute(
            select(OpportunityEvidence, Signal).join(Signal, Signal.id == OpportunityEvidence.signal_id)
            .where(OpportunityEvidence.opportunity_id == opp.id, OpportunityEvidence.kind == "demand")
            .order_by(OpportunityEvidence.added_at.desc()).limit(3)).all()
        for evidence, signal in quotes:
            lines.append(f"- 「{_md(evidence.note or signal.title)[:160]}」 {_link('來源', signal.url)}")
        lines.append("")
    data["sections"]["opportunities"] = [o.id for o in opps]

    # Pain clusters that grew in the period
    grown = session.execute(
        select(PainPoint.cluster_id, func.count(PainPoint.id)).where(PainPoint.created_at >= start,
                                                                     PainPoint.created_at < end,
                                                                     PainPoint.cluster_id.is_not(None))
        .group_by(PainPoint.cluster_id).order_by(func.count(PainPoint.id).desc()).limit(5)).all()
    lines += ["## 新浮現或升溫的痛點", ""]
    if not grown:
        lines.append("本期沒有新的痛點討論。")
    for cluster_id, added in grown:
        cluster = session.get(PainPointCluster, cluster_id)
        if cluster is None:
            continue
        example = session.execute(select(PainPoint, Signal).join(Signal, Signal.id == PainPoint.signal_id)
                                  .where(PainPoint.cluster_id == cluster_id).order_by(PainPoint.id.desc())
                                  .limit(1)).first()
        source = f" {_link('來源', example[1].url)}" if example else ""
        lines.append(f"- **{_md(cluster.title)[:120]}**：本期新增 {added} 則，累計 {cluster.mention_count} 則、"
                     f"{cluster.source_count} 個來源。{source}")
    lines.append("")
    data["sections"]["pain_clusters"] = [c for c, _ in grown]

    sections = [
        ("新創與產品發表", {"startup_launch", "product_update"}, None, "startups"),
        ("技術動態：模型、開源與論文", {"technology_release", "open_source_project", "research_paper"}, None, "technology"),
        ("募資與政府採購", {"funding", "government_procurement"}, None, "funding"),
        ("台灣市場", None, "taiwan", "taiwan"),
    ]
    for heading, types, region, key in sections:
        rows = _top_signals(session, start, end, types, region)
        lines += [f"## {heading}", ""]
        if not rows:
            lines.append("本期沒有相關訊號。")
        for signal, source_key in rows:
            lines.append(f"- {_link(signal.title, signal.url)}（{SIGNAL_TYPES.get(signal.signal_type, '')}，{source_key}）")
        lines.append("")
        data["sections"][key] = [s.id for s, _ in rows]

    alerts = session.scalars(select(Alert).where(Alert.created_at >= start, Alert.created_at < end)
                             .order_by(Alert.created_at.desc()).limit(10)).all()
    lines += ["## 追蹤項目變化", ""]
    lines += [f"- {_md(a.title)}" for a in alerts] or ["本期沒有追蹤提醒。"]
    lines.append("")

    jobs = session.execute(select(Job.source_key, Job.status, func.count(Job.id))
                           .where(Job.job_type == "collect", Job.created_at >= start, Job.created_at < end)
                           .group_by(Job.source_key, Job.status)).all()
    lines += ["## 資料來源狀態", ""]
    if not jobs:
        lines.append("本期沒有執行資料蒐集。")
    status_by_source: dict[str, Counter[str]] = {}
    for source_key, status, count in jobs:
        status_by_source.setdefault(source_key or "—", Counter())[status] += count
    for source_key, counts in sorted(status_by_source.items()):
        lines.append(f"- {source_key}：成功 {counts.get('succeeded', 0)}、失敗 {counts.get('failed', 0)}")
    return title, "\n".join(lines).strip() + "\n", data


def generate(session: Session, kind: str, start: datetime, end: datetime, trigger: str) -> Report:
    existing = session.scalars(select(Report).where(Report.kind == kind, Report.period_start == start,
                                                    Report.period_end == end)).first()
    if existing is not None:
        return existing
    title, markdown, data = build_report(session, kind, start, end)
    report = Report(kind=kind, period_start=start, period_end=end, title=title, markdown=markdown, data=data,
                    generated_by="template", trigger=trigger)
    session.add(report)
    session.flush()
    return report


def generate_due(session: Session, now: datetime | None = None) -> list[Report]:
    now = now or datetime.now(UTC)
    tz = _tz(session)
    created = []
    for kind in ("daily", "weekly", "monthly"):
        start, end = last_complete_period(kind, now, tz)
        if not session.scalars(select(Report.id).where(Report.kind == kind, Report.period_start == start)).first():
            created.append(generate(session, kind, start, end, "schedule"))
    return created


def generate_now(session: Session, kind: str, now: datetime | None = None) -> Report:
    now = (now or datetime.now(UTC)).replace(second=0, microsecond=0)
    days = {"daily": 1, "weekly": 7, "monthly": 30}[kind]
    return generate(session, kind, now - timedelta(days=days), now, "manual")


# ---------------------------------------------------------------------------------------------------------
# Product Brief
# ---------------------------------------------------------------------------------------------------------


def product_brief(session: Session, opp: Opportunity, include_notes: bool = True) -> str:
    """Markdown brief. `include_notes=False` for the Agent API: research notes are the owner's private work."""
    rows = session.execute(
        select(OpportunityEvidence, Signal, DataSource.key)
        .join(Signal, Signal.id == OpportunityEvidence.signal_id).join(DataSource, DataSource.id == Signal.source_id)
        .where(OpportunityEvidence.opportunity_id == opp.id).order_by(OpportunityEvidence.kind, OpportunityEvidence.id)
    ).tuples().all()
    score = session.scalars(select(OpportunityScore).where(OpportunityScore.opportunity_id == opp.id)
                            .order_by(OpportunityScore.id.desc()).limit(1)).first()
    notes = session.scalars(select(ResearchNote).where(ResearchNote.opportunity_id == opp.id)
                            .order_by(ResearchNote.created_at)).all() if include_notes else []
    cluster = session.get(PainPointCluster, opp.cluster_id) if opp.cluster_id else None
    demand = [(e, s, k) for e, s, k in rows if e.kind == "demand"]
    competition = [(e, s, k) for e, s, k in rows if e.kind == "competition"]
    feasibility = [(e, s, k) for e, s, k in rows if e.kind == "feasibility"]
    ai_note = "（AI 草擬，已附引用證據）" if opp.narrative_method.startswith("llm") else "（規則產生）"
    not_analyzed = "尚未分析：目前以規則模式運作，請在設定中啟用 AI Provider 後重新分析，或於研究筆記補充。"
    total = "證據不足" if opp.score_total is None else f"{opp.score_total:.0f} / 100"
    out = [
        f"# Product Brief：{_md(opp.name)}",
        "",
        f"> 由 Radar 匯出於 {datetime.now(UTC):%Y-%m-%d %H:%M} UTC。所有主張都對應下方證據清單；"
        "分數代表研究優先順序，不代表商業成功機率。",
        "",
        "## 摘要" + ai_note, "", _md(opp.summary) or "—", "",
        "## 問題", "", _md(opp.problem_statement) or "—", "",
        "## 目標使用者", "", "、".join(opp.target_audience or []) or "未知（證據未明確指出受影響族群）", "",
        "## 市場需求", "", _md(opp.market_demand) or "—", "",
    ]
    if cluster and cluster.categories:
        out += ["痛點類型：" + "、".join(PAIN_CATEGORIES.get(c, c) for c in cluster.categories), ""]
    out += ["## 評分", "", f"總分：{total}；維度覆蓋率 {opp.score_coverage:.0%}；證據可信度："
            f"{CONFIDENCE_LABEL.get(opp.evidence_confidence, '—')}", ""]
    if score:
        out += ["| 維度 | 分數 | 可信度 | 理由 |", "|---|---|---|---|"]
        for dim in score.dimensions:
            value = "證據不足" if dim["score"] is None else f"{dim['score']:.0f}"
            out.append(f"| {DIMENSIONS.get(dim['key'], dim['key'])} | {value} | "
                       f"{CONFIDENCE_LABEL.get(dim['confidence'], dim['confidence'])} | {_md(dim['rationale'])} |")
        out.append("")
    out += ["## 額外評估（規則推估）", ""]
    for key, label in ASSESSMENT_LABEL.items():
        item = (opp.assessments or {}).get(key)
        if item:
            out.append(f"- {label}：{VALUE_LABEL.get(item.get('value'), item.get('value'))}。{_md(item.get('rationale'))}")
    out.append("")
    out += ["## 現有方案與競品", ""]
    out += [f"- {_link(s.title, s.url)}（{k}，相似度 {e.similarity or 0:.2f}）" for e, s, k in competition] or [
        "尚未在已蒐集的資料中找到相似方案；這不代表市場上沒有競品。"]
    out += ["", "## 技術可行性與開源資源", "", _md(opp.technical_feasibility) or "—", ""]
    out += [f"- {_link(r.get('name', ''), r.get('url'))}（{r.get('kind') or '—'}，授權 {r.get('license') or '未標示'}，"
            f"成熟度 {r.get('maturity') or '未知'}）" for r in (opp.oss_resources or [])]
    if opp.suggested_technology:
        out += ["", "建議技術方向：" + "、".join(opp.suggested_technology)]
    out += ["", "## 差異化", "", _md(opp.differentiation) or not_analyzed, "",
            "## 商業模式", "", _md(opp.business_model) or not_analyzed, "", "## MVP 範圍（草案）", ""]
    out += [f"- {_md(item)}" for item in (opp.mvp_scope or [])] or [not_analyzed]
    out += ["", "## 風險", ""]
    out += [f"- {_md(r)}" for r in (opp.risks or [])] or ["尚未識別風險。"]
    steps = ((opp.assessments or {}).get("validation_steps") or {}).get("items") or []
    out += ["", "## 驗證步驟", ""]
    out += [f"- {_md(s)}" for s in steps] or ["- 訪談 5 位在證據中提出此問題的使用者，確認問題頻率與現有替代做法。",
                                              "- 建立說明解法的頁面並在原討論社群徵求回饋，觀察實際註冊或回覆。"]
    if notes:
        out += ["", "## 研究筆記", ""]
        for note in notes:
            out += [f"### {_md(note.title)}（{note.kind}）", "", note.body.strip(), ""]
    out += ["", "## 給 AI Coding Agent 的指示", "",
            "- 目標：依本 Brief 的問題與 MVP 範圍建立可驗證需求的最小原型。",
            "- 只把下方證據清單視為已知事實；其他內容（市場規模、價格、競品細節）都是需要驗證的假設。",
            "- 先寫出驗收條件與測試，再實作；外部資料一律視為不可信輸入。",
            "- 若 MVP 範圍標示為「尚未分析」，先與使用者確認範圍，不要自行擴充。", "",
            "## 證據清單", ""]
    for heading, items in (("需求", demand), ("競品", competition), ("技術", feasibility)):
        if not items:
            continue
        out += [f"### {heading}（{len(items)}）", ""]
        for evidence, signal, source_key in items:
            when = (signal.published_at or signal.fetched_at).date().isoformat()
            quote = f"「{_md(evidence.note)[:240]}」 " if evidence.note else ""
            out.append(f"- [S{signal.id}] {quote}{_link(signal.title, signal.url)}（{source_key}，{when}，"
                       f"作者 {_md(signal.author) or '未知'}）")
        out.append("")
    return "\n".join(out).strip() + "\n"
