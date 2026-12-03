"""Programmatic analytics computed from retrieved evidence only.

No numbers here come from Gemini. Sentiment uses VADER (a lexicon model tuned
for social media English); it is an estimate, shown with its sample size and
method, and suppressed when the sample is too small.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

from ..evidence.models import Evidence
from ..evidence.processing import parse_date, tokenize

_vader = None


def _sentiment(text: str) -> float | None:
    global _vader
    try:
        if _vader is None:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
            _vader = SentimentIntensityAnalyzer()
        return _vader.polarity_scores(text[:3000])["compound"]
    except Exception:
        return None


def compute(evidence: list[Evidence], question: str, analysis: dict[str, Any] | None, min_n: int = 5,
            language: str = "en") -> dict[str, Any]:
    n = len(evidence)
    out: dict[str, Any] = {"sample_size": n, "min_sample_for_charts": min_n, "charts_suppressed": n < min_n,
                           "disclaimer": "Computed from the sources DISCUTOX retrieved for this question. "
                                         "This is a search-result sample, not a representative survey."}
    platforms = Counter(e.platform_name for e in evidence)
    out["platforms"] = [{"label": k, "count": v} for k, v in platforms.most_common()]
    out["access"] = [{"label": k, "count": v} for k, v in Counter(e.access for e in evidence).most_common()]

    years = Counter()
    undated = 0
    for e in evidence:
        dt = parse_date(e.published)
        if dt:
            years[str(dt.year)] += 1
        else:
            undated += 1
    out["recency"] = {"by_year": [{"label": y, "count": c} for y, c in sorted(years.items())], "undated": undated}

    # Sentiment only where we have real text and English (VADER is English-only)
    texts = [(e, (e.content or e.snippet)) for e in evidence if len(e.content or e.snippet) >= 80]
    if language.startswith("en") and texts:
        buckets = Counter()
        per_platform: dict[str, Counter] = {}
        for e, t in texts:
            s = _sentiment(t)
            if s is None:
                continue
            label = "positive" if s >= 0.05 else ("negative" if s <= -0.05 else "neutral")
            buckets[label] += 1
            per_platform.setdefault(e.platform_name, Counter())[label] += 1
        total = sum(buckets.values())
        out["sentiment"] = {
            "n": total, "method": "VADER compound score per source (>=0.05 positive, <=-0.05 negative); "
                                  "sarcasm and mixed reviews are often misread",
            "counts": [{"label": k, "count": buckets.get(k, 0)} for k in ("positive", "neutral", "negative")],
            "by_platform": [{"platform": p, **{k: c.get(k, 0) for k in ("positive", "neutral", "negative")}}
                            for p, c in per_platform.items()],
            "suppressed": total < min_n,
        }
    else:
        out["sentiment"] = {"n": 0, "suppressed": True, "method": "skipped (non-English or no text)"}

    # Frequently mentioned terms (local, excludes question words)
    qset = set(tokenize(question))
    terms = Counter()
    for e in evidence:
        toks = [t for t in tokenize(f"{e.title} {e.content or e.snippet}") if t not in qset and len(t) > 3
                and not t.isdigit() and not re.match(r"^(https?|www|com)$", t)]
        terms.update(set(toks))    # document frequency, not raw counts
    out["top_terms"] = [{"label": t, "sources": c} for t, c in terms.most_common(15) if c >= 2]

    if analysis:
        themes = []
        for th in analysis.get("themes", []):
            ids = [i for i in th.get("source_ids", []) if any(e.eid == i for e in evidence)]
            themes.append({"label": th.get("label"), "stance": th.get("stance"), "sources": len(set(ids)),
                           "summary": th.get("summary", "")})
        out["themes"] = sorted(themes, key=lambda t: -t["sources"])
        out["themes_method"] = "Themes proposed by Gemini; source counts are computed by DISCUTOX from the cited ids."
        out["firsthand_sources"] = len({i for i in analysis.get("firsthand_ids", []) if any(e.eid == i for e in evidence)})
        out["promotional_sources"] = len({i for i in analysis.get("promotional_ids", []) if any(e.eid == i for e in evidence)})
    return out
