"""Tavily retrieval boundary with source metadata, deduplication, and transparent ordinal rubric."""
from datetime import datetime, timedelta, timezone
from typing import Protocol
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import httpx
from app.config import settings
from app.services.business_sector import demo_sector

_TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid", "ref"}


class ResearchProvider(Protocol):
    def market_context(self, business: dict) -> dict: ...
    def competitor_context(self, business: dict) -> dict: ...


class DemoResearchProvider:
    """Directional sample context; contains no claimed live facts."""

    def market_context(self, business: dict) -> dict:
        sector = demo_sector(business)
        if sector == "packaging":
            opportunities = [
                "Validate buyer specifications and pricing with product samples",
                "Test production yield, material consistency and supplier capacity at pilot scale",
            ]
            challenges = [
                "Performance and environmental claims need test or certification evidence",
                "Production economics and buyer willingness to pay are unverified",
            ]
        elif sector == "food":
            opportunities = [
                "Test repeat purchase and basket economics in a bounded delivery area",
                "Validate supplier availability and fulfillment quality with a small pilot",
            ]
            challenges = [
                "Spoilage, substitutions and last-mile costs need local measurement",
                "Demand and order density have not been independently verified",
            ]
        elif sector == "education":
            opportunities = [
                "Test learning outcomes and educator adoption with a small cohort",
                "Validate school or family willingness to pay before expanding content",
            ]
            challenges = [
                "Curriculum fit, learner outcomes and teacher workflow need validation",
                "Student privacy and consent requirements depend on the launch market",
            ]
        else:
            opportunities = [
                "Pilot a focused customer segment before scaling",
                "Measure repeat demand and willingness to pay",
            ]
            challenges = [
                "Demand has not been independently verified",
                "Customer acquisition cost may constrain growth",
            ]
        return {
            "opportunities": opportunities,
            "challenges": challenges,
            "evidence_classification": "Demo hypothesis; no live research was retrieved",
            "evidence_assessment": {"quality": "Not assessed", "basis": "Demo mode has no live external sources."},
            "sources": [],
        }

    def competitor_context(self, business: dict) -> dict:
        return {
            "evidence_classification": "Demo hypothesis; no live research was retrieved",
            "evidence_assessment": {"quality": "Not assessed", "basis": "Demo mode has no live external sources."},
            "sources": [],
        }


class TavilyResearchProvider:
    """Fetch live web evidence and preserve returned metadata without invented citations."""

    def market_context(self, business: dict) -> dict:
        query = " ".join(str(business.get(k) or "") for k in ("industry", "location", "target_customers", "idea")).strip()
        return self._search(query)

    def competitor_context(self, business: dict) -> dict:
        parts = [str(business.get(k) or "").strip() for k in ("industry", "location", "target_customers", "idea")]
        core = " ".join(p for p in parts if p)
        queries = [
            f"direct competitors alternatives {core}".strip(),
            f"pricing substitutes {core}".strip(),
        ]
        return self._search_multi(queries)

    def _process_results(self, raw_items: list, retrieved_at: str) -> tuple[list[dict], int, int]:
        sources = []
        seen_urls = set()
        seen_fingerprints = set()
        duplicate_count = 0
        skipped_count = 0
        for item in raw_items:
            if not isinstance(item, dict):
                skipped_count += 1
                continue
            url = item.get("url")
            if not isinstance(url, str) or not url.strip():
                skipped_count += 1
                continue
            try:
                parts = urlsplit(url.strip())
                if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
                    raise ValueError("invalid URL")
                cleaned_query = urlencode(
                    [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in _TRACKING_PARAMS]
                )
                normalized = urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), cleaned_query, ""))
            except (ValueError, TypeError):
                skipped_count += 1
                continue
            if normalized in seen_urls:
                duplicate_count += 1
                continue

            title = str(item.get("title") or "").strip() or "Untitled source"
            snippet = str(item.get("content") or "")
            fingerprint = (title.lower(), " ".join(snippet.lower().split())[:140])
            if title != "Untitled source" and len(fingerprint[1]) >= 25 and fingerprint in seen_fingerprints:
                duplicate_count += 1
                continue

            seen_urls.add(normalized)
            if len(fingerprint[1]) >= 25:
                seen_fingerprints.add(fingerprint)

            score = item.get("score")
            try:
                relevant = score is not None and float(score) >= 0.5
            except (TypeError, ValueError):
                relevant = False
            parsed_url = httpx.URL(url)
            pub_date = item.get("published_date")
            pub_clean = str(pub_date).strip() if pub_date and str(pub_date).strip() else None
            recency_status = "publication_date_unavailable"
            if pub_clean:
                try:
                    pub_parsed = datetime.fromisoformat(pub_clean.replace("Z", "+00:00")).date()
                    cutoff = datetime.now(timezone.utc).date() - timedelta(days=730)
                    recency_status = "recent_within_730_days" if pub_parsed >= cutoff else "dated_over_730_days"
                except ValueError:
                    recency_status = "publication_date_unavailable"
            sources.append({
                "title": title,
                "url": url.strip(),
                "source_domain": parts.netloc.lower(),
                "description": snippet,
                "relevant_context": snippet,
                "score": score,
                "relevance_assessment": "Tavily relevance score >= 0.5" if relevant else "Relevance requires review",
                "retrieved_at": retrieved_at,
                "published_date": pub_clean,
                "recency_status": recency_status,
                "claim_provenance": "Retrieved web snippet (unverified third-party source)",
                "url_verification": (
                    "HTTPS URL returned by Tavily; destination not independently verified"
                    if parsed_url.scheme == "https"
                    else "URL returned by Tavily; destination not independently verified"
                ),
            })
        return sources, duplicate_count, skipped_count

    def _assess(self, sources: list[dict], duplicate_count: int, skipped_count: int) -> dict:
        relevant_count = sum(source["relevance_assessment"].startswith("Tavily") for source in sources)
        recent_count = 0
        dated_count = 0
        cutoff = datetime.now(timezone.utc).date() - timedelta(days=730)
        for source in sources:
            published = source.get("published_date")
            if published:
                try:
                    source_date = datetime.fromisoformat(str(published).replace("Z", "+00:00")).date()
                    dated_count += 1
                    if source_date >= cutoff:
                        recent_count += 1
                except ValueError:
                    pass
        if not sources:
            quality = "No retrieved evidence"
        elif relevant_count < 2:
            quality = "Limited"
        elif recent_count:
            quality = "Moderate"
        elif dated_count:
            quality = "Limited; retrieved sources are dated"
        else:
            quality = "Moderate; publication recency unavailable"
        assessment = {
            "quality": quality,
            "source_count": len(sources),
            "relevant_count": relevant_count,
            "recent_publication_count": recent_count,
            "dated_publication_count": dated_count,
            "duplicate_count": duplicate_count,
            "skipped_result_count": skipped_count,
            "basis": (
                "Ordinal rubric: relevance uses provider score >= 0.5; recency counts provider publication dates "
                "within 730 days. URL retrieval is not independent source verification. Missing publication dates "
                "are not treated as recent."
            ),
        }
        return {
            "opportunities": [],
            "challenges": [],
            "evidence_classification": "Tavily-retrieved web sources; Gemini interpretation is separate and requires review",
            "evidence_assessment": assessment,
            "sources": sources,
        }

    def _search(self, query: str) -> dict:
        response = httpx.post(
            "https://api.tavily.com/search",
            json={
                "api_key": settings.tavily_api_key,
                "query": query,
                "search_depth": "basic",
                "max_results": 5,
                "include_answer": False,
            },
            timeout=15,
        )
        response.raise_for_status()
        payload = response.json()
        retrieved_at = datetime.now(timezone.utc).isoformat()
        sources, dup_count, skipped_count = self._process_results(payload.get("results", []), retrieved_at)
        return self._assess(sources, dup_count, skipped_count)

    def _search_multi(self, queries: list[str]) -> dict:
        all_results = []
        retrieved_at = datetime.now(timezone.utc).isoformat()
        for q in queries:
            if not q.strip():
                continue
            response = httpx.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": settings.tavily_api_key,
                    "query": q,
                    "search_depth": "basic",
                    "max_results": 5,
                    "include_answer": False,
                },
                timeout=15,
            )
            response.raise_for_status()
            all_results.extend(response.json().get("results", []))
        sources, dup_count, skipped_count = self._process_results(all_results, retrieved_at)
        return self._assess(sources, dup_count, skipped_count)


def get_research_provider():
    return TavilyResearchProvider() if settings.tavily_api_key else DemoResearchProvider()
