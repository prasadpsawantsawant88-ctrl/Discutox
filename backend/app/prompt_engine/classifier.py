"""Deterministic question classification.

Obvious cases are classified locally (no API call). Only low-confidence or
multi-intent questions are sent to the lightweight classification prompt.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

RULES: list[tuple[str, float, re.Pattern]] = [
    ("comparison", 0.9, re.compile(r"\b(vs\.?|versus|compared? (to|with)|head[- ]to[- ]head)\b|\bcompare\b", re.I)),
    ("comparison", 0.88, re.compile(r"\bwhich\b[^?]{0,60}\b(better|best|prefer|choose|pick|go with)\b[^?]*\bor\b|\b(better|prefer)\b[^?]{0,40}:\s*\S[^?]*\bor\b", re.I)),
    ("comparison", 0.86, re.compile(r"^(should i|is|are|do|does|would)\b[^?]{0,50}?\b[\w.+#-]+\s+or\s+[\w.+#-]+\b[^?]*\b(better|learn|buy|choose|use|pick|go (for|with)|worth)\b|^(should i) (learn|buy|choose|use|pick|get)\b[^?]*\bor\b", re.I)),
    ("employer", 0.9, re.compile(r"\b(work(ing)? (at|for)|employees? (say|think|review)|company culture|work[- ]life balance|management at|layoffs? at|glassdoor|ambitionbox|interview (process|experience) at)\b", re.I)),
    ("career", 0.8, re.compile(r"\b(mba|degree|masters?|course|certification|bootcamp|career|job market|salary|salaries|worth (learning|studying|doing)|switch(ing)? (to|careers?)|hiring)\b", re.I)),
    ("fact_check", 0.85, re.compile(r"\b(is it true|true that|fact[- ]check|really (true|happen)|hoax|debunk|did .+ really|myth)\b", re.I)),
    ("investment", 0.85, re.compile(r"\b(stock|shares?|invest(ing|ment)?|crypto|bitcoin|ipo|bullish|bearish|portfolio|valuation)\b", re.I)),
    ("pain_points", 0.8, re.compile(r"\b(complain(ts?)?|problems?|issues?|frustrat\w*|pain points?|annoy\w*|hate about|struggles?)\b", re.I)),
    ("market", 0.75, re.compile(r"\b(business opportunit\w*|market (gap|opportunit\w*)|unmet needs?|startup idea|demand for)\b", re.I)),
    ("trend", 0.75, re.compile(r"\b(trend(ing|s)?|over time|changed|changing|lately|these days|recently|in 20\d\d|nowadays|shift(ed|ing)?)\b", re.I)),
    ("technology", 0.75, re.compile(r"\b(react|vue|angular|python|rust|golang|javascript|typescript|kubernetes|docker|framework|library|api|database|llm|developers?|programming|power ?bi|tableau|excel|sql)\b", re.I)),
    ("product", 0.75, re.compile(r"\b(laptop|phone|car|ev|electric vehicle|headphones?|camera|app|product|review|worth (buying|it)|bought|owning|ownership|battery)\b", re.I)),
    ("contrarian", 0.85, re.compile(r"\b(overrated|counter ?arguments?|opposing (views?|opinions?)|devil'?s advocate|downsides? nobody)\b", re.I)),
]

FOLLOWUP_RE = re.compile(
    r"^(and|but|also|so|what about|how about|why|what else|tell me more|more on|expand|elaborate|"
    r"can you|could you|summari[sz]e|shorter|longer|in short|explain|which of (those|these)|"
    r"what do (they|people) say about (that|it|this)|is (that|it|this))\b|\b(it|that|this|those|these|they|them)\b\??$",
    re.I)

COMPARE_SPLIT = re.compile(r"\s+(?:vs\.?|versus|or|compared to|compared with|against)\s+", re.I)


@dataclass
class LocalClassification:
    category: str
    confidence: float
    secondary: list[str] = field(default_factory=list)
    compare_entities: list[str] = field(default_factory=list)
    time_sensitive: bool = False
    looks_like_followup: bool = False
    needs_llm: bool = False


def _compare_entities(q: str) -> list[str]:
    core = re.sub(r"[?.!]+$", "", q).strip()
    if ":" in core:
        core = core.split(":", 1)[1]
    parts = [p.strip(" ,:;") for p in COMPARE_SPLIT.split(core) if p.strip()]
    if len(parts) < 2:
        return []
    left = re.split(r"\b(?:about|between|of|is|are|for|choose|pick|buy|use|learn|should i)\b", parts[0], flags=re.I)[-1].strip(" ,:")
    left = " ".join(left.split(",")[-1].split()[-4:])
    rest = []
    for p in parts[1:]:
        p = re.split(r"\b(?:according|for|in|among|when|if|better|worse|is|are)\b", p, flags=re.I)[0].strip(" ,")
        rest.append(" ".join(p.split()[:4]))
    return [e for e in [left, *rest] if e][:4]


def classify_locally(question: str, has_history: bool = False) -> LocalClassification:
    q = question.strip()
    scores: dict[str, float] = {}
    for cat, weight, pat in RULES:
        if pat.search(q):
            scores[cat] = max(scores.get(cat, 0), weight)
    time_sensitive = bool(re.search(r"\b(latest|recent(ly)?|new|now|today|this (year|month|week)|20(2[5-9]|3\d)|launch(ed)?)\b", q, re.I))
    followup = has_history and (len(q.split()) <= 7 or bool(FOLLOWUP_RE.search(q)))
    if not scores:
        return LocalClassification("general", 0.55, time_sensitive=time_sensitive,
                                   looks_like_followup=followup, needs_llm=len(q.split()) > 4)
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    # topical categories (technology/product) are weaker than intent categories when both match
    intent_first = [c for c, _ in ranked if c not in ("technology", "product", "trend")]
    primary = intent_first[0] if intent_first else ranked[0][0]
    conf = scores[primary]
    secondary = [c for c, _ in ranked if c != primary][:2]
    compare = _compare_entities(q) if primary == "comparison" else []
    if primary == "comparison" and len(compare) < 2:
        conf = 0.6
    # several strong intents -> ask the model to arbitrate
    strong = [c for c, s in ranked if s >= 0.8 and c not in ("technology", "product")]
    needs_llm = conf < 0.75 or len(strong) >= 3
    return LocalClassification(primary, conf, secondary, compare, time_sensitive, followup, needs_llm)
