"""Local evidence processing: canonical URLs, dedup, BM25 ranking, diversity, passage selection.

All deterministic and local, so no Gemini requests are spent here.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Iterable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from rapidfuzz import fuzz

from .models import Candidate

TRACKING_PARAMS = re.compile(r"^(utm_|fbclid$|gclid$|ref$|ref_src$|share_id$|context$|si$|igshid$|mc_|_ga$|rdt$|sort$|tl$|sh$)", re.I)
KEEP_PARAMS = {"v", "id", "q", "p", "page", "topic", "story", "threadid", "showtopic", "f"}
STOPWORDS = set("""a an the and or but if of to in on for with at by from as is are was were be been being it its this that these
those i you he she we they them their our your my me what which who whom how why when where do does did not no yes can could
should would will just about into over than then so such very more most some any all also there here have has had
people say saying said think anyone really get got like one""".split())
TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#.\-]*", re.I)


def tokenize(text: str) -> list[str]:
    return [t.lower().strip(".-") for t in TOKEN_RE.findall(text or "") if t.lower() not in STOPWORDS and len(t) > 1]


def canonical_url(url: str) -> str:
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return url
    host = (p.hostname or "").lower()
    for prefix in ("www.", "m.", "old.", "new.", "mobile.", "amp."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    path = re.sub(r"/+", "/", p.path or "/")
    if host.endswith("reddit.com"):
        m = re.match(r"(/r/[^/]+/comments/[a-z0-9]+)", path, re.I)
        if m:
            path = m.group(1).lower()
    if host == "youtu.be":
        host, path = "youtube.com", "/watch"
        query = [("v", (p.path or "/").strip("/"))]
    else:
        query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=False)
                 if not TRACKING_PARAMS.match(k) and k.lower() in KEEP_PARAMS]
    path = path.rstrip("/") or "/"
    return urlunsplit(("https", host, path, urlencode(sorted(query)), ""))


def is_homepage(url: str) -> bool:
    p = urlsplit(url)
    path = (p.path or "/").strip("/")
    if not path and not p.query:
        return True
    # bare community / profile / tag index pages are not discussions
    return bool(re.fullmatch(r"(r/[^/]+|user/[^/]+|u/[^/]+|tag/[^/]+|topic/[^/]+|c/[^/]+|search|explore|hashtag/[^/]+)", path, re.I))


def dedupe(cands: list[Candidate]) -> tuple[list[Candidate], int]:
    """Remove exact (canonical URL) and near duplicates (cross-posts / mirrored titles)."""
    kept: list[Candidate] = []
    seen: dict[str, Candidate] = {}
    removed = 0
    for c in cands:
        c.canonical_url = c.canonical_url or canonical_url(c.url)
        prev = seen.get(c.canonical_url)
        if prev:
            removed += 1
            # keep the richer record
            if len(c.content) > len(prev.content):
                prev.content, prev.access = c.content, c.access or prev.access
            if len(c.snippet) > len(prev.snippet):
                prev.snippet = c.snippet
            continue
        dup = False
        for k in kept:
            if c.title and k.title and len(c.title) > 25 and fuzz.token_set_ratio(c.title, k.title) >= 95:
                dup = True
            elif c.content and k.content and len(c.content) > 300 and \
                    fuzz.ratio(c.content[:400], k.content[:400]) >= 92:
                dup = True
            if dup:
                k.meta.setdefault("duplicates", []).append(c.url)
                break
        if dup:
            removed += 1
            continue
        seen[c.canonical_url] = c
        kept.append(c)
    return kept, removed


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.4, b: float = 0.72):
        self.docs = docs
        self.k1, self.b = k1, b
        self.avgdl = (sum(len(d) for d in docs) / len(docs)) if docs else 0
        df: Counter = Counter()
        for d in docs:
            df.update(set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in docs]

    def score(self, query: list[str], i: int) -> float:
        tf, dl = self.tf[i], len(self.docs[i]) or 1
        s = 0.0
        for t in set(query):
            if t in tf:
                f = tf[t]
                s += self.idf.get(t, 0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1)))
        return s


DISCUSSION_KINDS = {"forum", "qa", "reviews", "social", "professional"}


def _age_days(published: str | None) -> float | None:
    dt = parse_date(published)
    if dt is None:
        return None
    return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 86400)


def parse_date(published: str | None) -> datetime | None:
    if not published:
        return None
    for candidate in (published.strip(), published.strip()[:10]):
        try:
            dt = datetime.fromisoformat(candidate)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def rank(cands: list[Candidate], question: str, queries: Iterable[str], *, time_sensitive: bool,
         platform_kind: dict[str, str]) -> list[tuple[Candidate, float]]:
    if not cands:
        return []
    qterms = tokenize(question) * 2 + [t for q in queries for t in tokenize(q)]
    docs = [tokenize(f"{c.title} {c.title} {c.snippet} {c.content[:4000]}") for c in cands]
    bm = BM25(docs)
    raw = [bm.score(qterms, i) for i in range(len(cands))]
    top = max(raw) or 1.0
    out = []
    for c, r in zip(cands, raw):
        s = r / top
        kind = platform_kind.get(c.platform, "web")
        if kind in DISCUSSION_KINDS:
            s += 0.15
        if c.access in ("full", "partial") or len(c.content) > 500:
            s += 0.1
        if c.meta.get("injection_suspect"):
            s -= 0.1        # down-weight, but keep: the opinion may still be relevant
        age = _age_days(c.published)
        if time_sensitive and age is not None:
            s += 0.2 if age < 180 else (0.05 if age < 540 else -0.1)
        if is_homepage(c.url):
            s -= 1.0
        out.append((c, round(s, 4)))
    out.sort(key=lambda x: -x[1])
    return out


def select_diverse(ranked: list[tuple[Candidate, float]], limit: int, max_share: float,
                   min_score: float = 0.05) -> list[tuple[Candidate, float]]:
    """Take the best items while capping any single platform's share (keeps minority platforms visible)."""
    cap = max(2, math.ceil(limit * max_share))
    counts: Counter = Counter()
    chosen, overflow = [], []
    for c, s in ranked:
        if s < min_score or is_homepage(c.url):
            continue
        if counts[c.platform] < cap:
            chosen.append((c, s))
            counts[c.platform] += 1
        else:
            overflow.append((c, s))
        if len(chosen) >= limit:
            break
    if len(chosen) < limit:  # nothing else to show: relax the cap
        chosen.extend(overflow[: limit - len(chosen)])
    return chosen


def select_passages(text: str, query_terms: list[str], max_chars: int) -> str:
    """Pick the most relevant paragraphs (kept in original order) within a character budget."""
    text = text.strip()
    if len(text) <= max_chars:
        return text
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?=[-*•] )", text) if len(p.strip()) > 30]
    if not paras:
        return text[:max_chars]
    # split very long paragraphs into sentence windows
    units: list[str] = []
    for p in paras:
        if len(p) > 700:
            sents = re.split(r"(?<=[.!?])\s+", p)
            buf = ""
            for s in sents:
                if len(buf) + len(s) > 600 and buf:
                    units.append(buf.strip())
                    buf = ""
                buf += s + " "
            if buf.strip():
                units.append(buf.strip())
        else:
            units.append(p)
    qset = set(query_terms)
    scored = []
    for i, u in enumerate(units):
        toks = tokenize(u)
        overlap = sum(1 for t in toks if t in qset)
        first_person = len(re.findall(r"\b(I|I'm|I've|my|we|our)\b", u))
        scored.append((overlap / (1 + math.log(1 + len(toks))) + 0.15 * min(first_person, 3) + (0.3 if i == 0 else 0), i))
    scored.sort(key=lambda x: -x[0])
    picked, used = [], 0
    for _, i in scored:
        if used + len(units[i]) > max_chars:
            continue
        picked.append(i)
        used += len(units[i]) + 2
    if not picked:
        return units[scored[0][1]][:max_chars]
    return "\n\n".join(units[i] for i in sorted(picked))
