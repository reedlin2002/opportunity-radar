"""Normalisation helpers and the deterministic classifier (public functions only)."""

from __future__ import annotations

from radar.pipeline.classify import ClassifierInput, classify
from radar.sources.github import clean_issue_body
from radar.sources.hackernews import comment_title, parse_launch_title, parse_show_title
from radar.sources.huggingface import estimate_parameters
from radar.textutil import canonicalize_url, content_hash, html_to_text


def test_canonical_url_strips_tracking_and_www() -> None:
    a = canonicalize_url("https://www.Example.com/post/?utm_source=x&ref=hn&id=3#top")
    b = canonicalize_url("http://example.com/post?id=3")
    assert a == b == "https://example.com/post?id=3"


def test_content_hash_ignores_case_whitespace_and_punctuation() -> None:
    assert content_hash("Offline OCR tool?", "Needs  to run LOCALLY.") == content_hash("offline ocr tool", "needs to run locally")
    assert content_hash("a", "b") != content_hash("a", "c")


def test_html_to_text_keeps_paragraphs() -> None:
    assert html_to_text("<p>One &amp; two</p><p>Three</p>") == "One & two\nThree"


def test_launch_hn_title_parsing() -> None:
    parsed = parse_launch_title("Launch HN: Simantic (YC F26) – Firmware Simulation for AI Agents")
    assert parsed == {"name": "Simantic", "batch": "F26", "tagline": "Firmware Simulation for AI Agents"}
    assert parse_show_title("Show HN: Nearleaf – one note on phone, Mac and web")["name"] == "Nearleaf"
    assert parse_show_title("Show HN: I spent a year building a thing that does many things for people – v2") is None


def test_comment_title_prefers_matched_sentence() -> None:
    body = "Sure. I wish there was a way to sync notes offline between phone and laptop. Anyway."
    assert comment_title(body, "I wish there was") == "I wish there was a way to sync notes offline between phone and laptop."
    assert comment_title("Right? > quoted. This is a longer second sentence here.", None).startswith("This is a longer")


def test_issue_template_boilerplate_is_removed() -> None:
    body = "### Preflight Checklist\n- [x] I have searched existing requests\n### Problem\nExport to CSV is missing.\n```code```"
    assert clean_issue_body(body) == "Export to CSV is missing."


def test_parameter_estimate_from_model_name() -> None:
    est = estimate_parameters("Qwen/Qwen4-35B-A3B")
    assert est["params_b"] == 35.0 and est["active_params_b"] == 3.0 and est["int4_gb"] == 19.2
    assert estimate_parameters("google/gemma-270m")["params_b"] == 0.27
    assert estimate_parameters("org/model-without-size") == {}


def test_classifier_market_demand_with_verbatim_pain_sentence() -> None:
    result = classify(ClassifierInput(
        source_key="hackernews",
        title="Ask HN: Is there a tool to OCR receipts offline?",
        summary="I manually copy receipts into a spreadsheet every week. It is so tedious.",
        tags=["ask_hn"],
    ))
    assert result.signal_type == "market_demand"
    assert result.is_pain
    assert result.pain_sentence in ("Ask HN: Is there a tool to OCR receipts offline?",
                                    "I manually copy receipts into a spreadsheet every week.")
    assert "repetitive_work" in result.pain_categories and "offline_support" in result.pain_categories
    assert "OCR" in result.topics
    assert any("痛點規則" in r for r in result.rationale)


def test_classifier_uses_issue_title_for_feature_requests() -> None:
    result = classify(ClassifierInput(
        source_key="github", title="[Feature Request]Need the client to support wayland", summary="Body text",
        tags=["issue", "feature request"], extra={"labels": ["feature request"]},
    ))
    assert result.signal_type == "feature_request"
    assert result.pain_sentence == "Need the client to support wayland"


def test_classifier_ignores_quoted_text_in_comments() -> None:
    result = classify(ClassifierInput(
        source_key="hackernews", title="Interesting point about pricing models.",
        summary=">Investors are frustrated with the opacity of the company\nI think the article is fair.",
        tags=["comment"],
    ))
    assert result.pain_sentence is None or not result.pain_sentence.startswith(">")


def test_classifier_detects_launch_funding_and_taiwan() -> None:
    launch = classify(ClassifierInput(source_key="hackernews", title="Launch HN: Foo (YC W26) – Bar", summary="",
                                      extra={"launch": {"name": "Foo", "batch": "W26", "tagline": "Bar"}}))
    assert launch.signal_type == "startup_launch"
    funding = classify(ClassifierInput(source_key="rss:ithome", title="台灣新創完成 A 輪募資，將擴大 AI 醫療布局", summary=""))
    assert funding.signal_type == "funding" and funding.region == "taiwan"
    assert "Healthcare" in funding.industries


def test_classifier_chinese_pain_cues() -> None:
    result = classify(ClassifierInput(source_key="manual", title="有沒有可以離線辨識發票的工具？",
                                      summary="每個月都要手動輸入發票，好麻煩，而且不想把個資上傳到雲端。"))
    assert result.signal_type == "market_demand"
    assert {"offline_support", "repetitive_work", "privacy"} <= set(result.pain_categories)
    assert result.severity >= 1
