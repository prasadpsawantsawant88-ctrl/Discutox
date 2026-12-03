"""Deterministic citation validation.

Gemini cites evidence ids ([S4]). This module:
  * drops ids that do not exist (never shown to the user as links)
  * renumbers valid ids to [1], [2] … in order of first use
  * checks quoted text against the cited evidence (fuzzy, verbatim-ish)
  * scores lexical support between each cited sentence and its sources
  * flags sentences that rely only on snippet-level evidence
It does NOT claim a statement is true; it checks traceability.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from rapidfuzz import fuzz

from ..evidence.models import Evidence
from ..evidence.processing import tokenize

CITE_GROUP_RE = re.compile(r"\[\s*(S\d+(?:\s*[,;]\s*S?\d+)*)\s*\]")
SINGLE_ID_RE = re.compile(r"S?(\d+)")
QUOTE_RE = re.compile(r"[\"“]([^\"”]{20,400})[\"”]")
FOLLOWUP_MARK = "<<<FOLLOWUPS>>>"
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])|\n+")


@dataclass
class ClaimCheck:
    index: int
    sentence: str
    ids: list[str]
    support: float
    snippet_only: bool
    weak: bool


@dataclass
class ValidationResult:
    markdown: str
    citations: list[dict[str, Any]]
    followups: list[str]
    invalid_ids: list[str] = field(default_factory=list)
    claims: list[ClaimCheck] = field(default_factory=list)
    quotes_checked: int = 0
    quotes_unverified: list[str] = field(default_factory=list)
    uncited_sentences: int = 0
    id_map: dict[str, int] = field(default_factory=dict)

    @property
    def weak_claims(self) -> list[ClaimCheck]:
        return [c for c in self.claims if c.weak]

    def report(self) -> dict[str, Any]:
        return {
            "citations_used": len(self.citations),
            "invalid_ids_removed": self.invalid_ids,
            "claims_checked": len(self.claims),
            "weak_support_claims": [{"sentence": c.sentence[:200], "ids": c.ids, "support": round(c.support, 2)}
                                    for c in self.weak_claims],
            "snippet_only_claims": sum(1 for c in self.claims if c.snippet_only),
            "quotes_checked": self.quotes_checked,
            "quotes_unverified": self.quotes_unverified,
            "uncited_substantive_sentences": self.uncited_sentences,
            "method": "deterministic: id existence, fuzzy quote match (>=88), lexical overlap support (>=0.18)",
        }


def split_followups(text: str) -> tuple[str, list[str]]:
    if FOLLOWUP_MARK not in text:
        return text.strip(), []
    body, tail = text.split(FOLLOWUP_MARK, 1)
    follow: list[str] = []
    m = re.search(r"\[.*\]", tail, re.S)
    if m:
        try:
            follow = [str(x).strip() for x in json.loads(m.group(0)) if str(x).strip()][:4]
        except json.JSONDecodeError:
            follow = []
    if not follow:
        follow = [ln.strip(" -*•\"") for ln in tail.splitlines() if len(ln.strip()) > 8][:3]
    return body.strip(), [f[:200] for f in follow]


def _expand_ids(group: str) -> list[str]:
    return [f"S{m}" for m in SINGLE_ID_RE.findall(group)]


def _support(sentence: str, evs: list[Evidence]) -> float:
    words = {t for t in tokenize(re.sub(r"\[[^\]]*\]", "", sentence)) if len(t) > 3}
    if not words:
        return 1.0
    pool: set[str] = set()
    for e in evs:
        pool.update(tokenize(e.text_for_matching()))
    hits = sum(1 for w in words if w in pool or any(p.startswith(w[:6]) for p in pool if len(w) > 6))
    return hits / len(words)


def validate(answer: str, evidence: dict[str, Evidence], *, weak_threshold: float = 0.18) -> ValidationResult:
    body, followups = split_followups(answer)
    invalid: list[str] = []
    id_map: dict[str, int] = {}

    def renumber(m: re.Match) -> str:
        nums = []
        for eid in _expand_ids(m.group(1)):
            if eid not in evidence:
                invalid.append(eid)
                continue
            if eid not in id_map:
                id_map[eid] = len(id_map) + 1
            n = id_map[eid]
            if n not in nums:
                nums.append(n)
        return "".join(f"[{n}]" for n in nums)

    # claim checks use the original ids, so run them before renumbering
    claims: list[ClaimCheck] = []
    uncited = 0
    for i, sent in enumerate(s for s in SENT_SPLIT.split(body) if s.strip()):
        ids = [e for g in CITE_GROUP_RE.findall(sent) for e in _expand_ids(g) if e in evidence]
        stripped = sent.strip()
        is_heading = stripped.startswith("#") or (stripped.startswith("|") and set(stripped) <= set("|-: "))
        if not ids:
            if not is_heading and len(stripped.split()) >= 14 and not stripped.endswith(":"):
                uncited += 1
            continue
        evs = [evidence[e] for e in dict.fromkeys(ids)]
        sup = _support(sent, evs)
        snippet_only = all(e.access in ("snippet", "metadata") for e in evs)
        claims.append(ClaimCheck(i, stripped, list(dict.fromkeys(ids)), sup, snippet_only, sup < weak_threshold))

    quotes_unverified: list[str] = []
    quotes = QUOTE_RE.findall(body)
    all_text = "\n".join(e.text_for_matching() for e in evidence.values())
    for q in quotes:
        if fuzz.partial_ratio(q.lower(), all_text.lower()) < 88:
            quotes_unverified.append(q[:160])

    rendered = CITE_GROUP_RE.sub(renumber, body)
    rendered = re.sub(r"\[(?:S\d+)\]", "", rendered)               # stray malformed ids
    rendered = re.sub(r"(\[\d+\])(\s*\1)+", r"\1", rendered)       # collapse repeats
    rendered = re.sub(r"https?://[^\s)\]]+", lambda m: m.group(0) if _url_in_evidence(m.group(0), evidence) else "", rendered)
    rendered = re.sub(r"\[([^\]]+)\]\(\s*\)", r"\1", rendered)       # links whose invented URL was removed

    citations = []
    for eid, n in sorted(id_map.items(), key=lambda kv: kv[1]):
        pub = evidence[eid].public()
        citations.append({"n": n, **pub})
    return ValidationResult(rendered.strip(), citations, followups, sorted(set(invalid)), claims,
                            len(quotes), quotes_unverified, uncited, id_map)


def _url_in_evidence(url: str, evidence: dict[str, Evidence]) -> bool:
    u = url.rstrip(").,]")
    return any(u.startswith(e.url) or e.url.startswith(u) for e in evidence.values())


def apply_corrections(answer_with_ids: str, claims: list[ClaimCheck], items: list[Any]) -> str:
    """Apply model-proposed corrections to flagged sentences (only ids already cited may be used)."""
    by_index = {i: c for i, c in enumerate(claims)}
    out = answer_with_ids
    for it in items:
        c = by_index.get(getattr(it, "index", -1))
        if not c or c.sentence not in out:
            continue
        if it.action == "remove":
            out = out.replace(c.sentence, "")
        elif it.action == "revise" and it.revised.strip():
            new_ids = {e for g in CITE_GROUP_RE.findall(it.revised) for e in _expand_ids(g)}
            if new_ids and not new_ids <= set(c.ids):
                continue        # corrections may not introduce new sources
            revised = it.revised.strip()
            if not new_ids:
                revised += "".join(f"[{e}]" for e in c.ids)
            out = out.replace(c.sentence, revised)
    return re.sub(r"\n{3,}", "\n\n", out)


def drop_sentences_containing(text: str, fragments: list[str]) -> tuple[str, int]:
    """Remove whole sentences that contain unverifiable quotations (safer than keeping a misattribution)."""
    removed = 0
    lines = text.split("\n")
    for i, line in enumerate(lines):
        parts = re.split(r"(?<=[.!?])\s+", line)
        kept = []
        for part in parts:
            if any(f[:60] in part for f in fragments):
                removed += 1
                continue
            kept.append(part)
        lines[i] = " ".join(kept)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip(), removed


def to_markdown_with_sources(markdown: str, citations: list[dict[str, Any]]) -> str:
    """Copy/export form: answer + numbered source list with real links."""
    if not citations:
        return markdown
    lines = [markdown, "", "**Sources**", ""]
    for c in citations:
        date = f" ({c['published'][:10]})" if c.get("published") else ""
        access = "" if c["access"] in ("full", "partial") else f" — {c['access_label'].lower()}"
        lines.append(f"[{c['n']}] {c['title'] or c['url']} — {c['platform_name']}{date}{access}: {c['url']}")
    return "\n".join(lines)
