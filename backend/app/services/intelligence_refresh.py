"""Source snapshot comparison, change impact analysis, and strategic execution tracking."""
from datetime import date, datetime, timezone
from urllib.parse import urlsplit, urlunsplit


def _norm_url(url: str) -> str:
    try:
        parts = urlsplit((url or "").strip())
        return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), "", ""))
    except Exception:
        return (url or "").strip().lower()


def compare_source_lists(previous: list[dict], current: list[dict]) -> dict:
    """Identify newly found, no-longer-found, and materially changed sources between snapshots."""
    prev_map = {_norm_url(s.get("url", "")): s for s in (previous or []) if isinstance(s, dict) and s.get("url")}
    curr_map = {_norm_url(s.get("url", "")): s for s in (current or []) if isinstance(s, dict) and s.get("url")}

    added = [curr_map[k] for k in curr_map if k not in prev_map]
    removed = [prev_map[k] for k in prev_map if k not in curr_map]
    changed = []
    for k in curr_map:
        if k not in prev_map:
            continue
        old_s, new_s = prev_map[k], curr_map[k]
        diffs = []
        if (old_s.get("title") or "").strip() != (new_s.get("title") or "").strip():
            diffs.append("title")
        if (old_s.get("relevant_context") or "").strip() != (new_s.get("relevant_context") or "").strip():
            diffs.append("excerpt")
        if old_s.get("published_date") != new_s.get("published_date"):
            diffs.append("published_date")
        if diffs:
            changed.append(
                {
                    "url": new_s.get("url"),
                    "title": new_s.get("title"),
                    "changed_fields": diffs,
                }
            )
    return {
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "added": [{"title": s.get("title"), "url": s.get("url"), "published_date": s.get("published_date"), "retrieved_at": s.get("retrieved_at")} for s in added],
        "removed": [{"title": s.get("title"), "url": s.get("url")} for s in removed],
        "changed": changed,
    }


def summarize_refresh_impact(market_diff: dict | None, competitor_diff: dict | None, sources: list[dict]) -> dict:
    notes = []
    review_areas = []
    missing_pub_dates = sum(1 for s in sources if not s.get("published_date"))
    if market_diff:
        if market_diff["added_count"] or market_diff["removed_count"] or market_diff["changed_count"]:
            review_areas.append("Market assumptions & demand evidence")
            notes.append(
                f"Market sources changed: +{market_diff['added_count']} new, -{market_diff['removed_count']} no longer returned, {market_diff['changed_count']} materially updated."
            )
        else:
            notes.append("Market sources returned no material URL or excerpt changes compared with the prior snapshot.")
    if competitor_diff:
        if competitor_diff["added_count"] or competitor_diff["removed_count"] or competitor_diff["changed_count"]:
            review_areas.append("Competitor positioning & pricing")
            notes.append(
                f"Competitor sources changed: +{competitor_diff['added_count']} new, -{competitor_diff['removed_count']} no longer returned, {competitor_diff['changed_count']} materially updated."
            )
        else:
            notes.append("Competitor sources returned no material changes compared with the prior snapshot.")
    if missing_pub_dates:
        notes.append(f"{missing_pub_dates} retrieved source(s) did not include a provider publication date (retrieval timestamp recorded separately).")
    if not review_areas:
        notes.append("No automatic change was made to the original recommendation. Trigger a deliberate reassessment if your assumptions changed.")
    else:
        notes.append("Review the updated sources and trigger a deliberate reassessment if market or competitor conclusions need updating; the original analysis stays unchanged.")
    return {
        "requires_review": bool(review_areas),
        "review_areas": review_areas,
        "missing_publication_dates": missing_pub_dates,
        "notes": notes,
    }


def seed_tasks_from_roadmap(roadmap: dict) -> list[dict]:
    """Extract initial trackable strategy tasks from a saved roadmap."""
    tasks = []
    if not isinstance(roadmap, dict):
        return tasks
    for phase, default_priority in (("immediate", "high"), ("short_term", "medium"), ("medium_term", "low")):
        for item in roadmap.get(phase, []) or []:
            if not isinstance(item, dict):
                continue
            title = str(item.get("action") or item.get("milestone") or "").strip()
            if not title:
                continue
            parts = []
            if item.get("window"):
                parts.append(str(item["window"]))
            if item.get("resources"):
                parts.append("Resources: " + str(item["resources"]))
            indicators = item.get("success_indicators") or item.get("success_indicator")
            if indicators:
                ind_text = "; ".join(indicators) if isinstance(indicators, list) else str(indicators)
                parts.append("Success indicators: " + ind_text)
            tasks.append(
                {
                    "phase": phase,
                    "title": title[:300],
                    "milestone_detail": " | ".join(parts),
                    "priority": default_priority,
                    "status": "not_started",
                }
            )
    return tasks


def execution_summary(tasks: list) -> dict:
    today_iso = date.today().isoformat()
    total = len(tasks)
    completed = sum(1 for t in tasks if t.status == "completed")
    in_progress = sum(1 for t in tasks if t.status == "in_progress")
    blocked = sum(1 for t in tasks if t.status == "blocked")
    not_started = sum(1 for t in tasks if t.status == "not_started")
    overdue = sum(
        1
        for t in tasks
        if t.due_date and t.due_date < today_iso and t.status != "completed"
    )
    pct = round((completed / total) * 100) if total else 0
    return {
        "total": total,
        "completed": completed,
        "in_progress": in_progress,
        "blocked": blocked,
        "not_started": not_started,
        "overdue": overdue,
        "completion_percent": pct,
    }
