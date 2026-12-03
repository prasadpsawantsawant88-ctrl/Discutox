"""Evidence processing and citation validation."""
from app.citations.validator import apply_corrections, split_followups, to_markdown_with_sources, validate
from app.evidence.models import Candidate, Evidence
from app.evidence.processing import canonical_url, dedupe, is_homepage, rank, select_diverse, select_passages, tokenize
from app.prompt_engine.schemas import CorrectionItem


def ev(eid, text, access="full", url=None, title="t"):
    return Evidence(eid=eid, run_id="r", url=url or f"https://x.test/{eid}", canonical_url=f"https://x.test/{eid}",
                    platform="web", platform_name="Web", title=title, snippet="", content=text, access=access, provider="p")


# ---------------------------------------------------------------- urls
def test_canonical_url():
    a = canonical_url("https://old.reddit.com/r/PowerBI/comments/abc123/some_title/?utm_source=share&context=3")
    b = canonical_url("https://www.reddit.com/r/powerbi/comments/abc123/")
    assert a == b
    assert canonical_url("https://youtu.be/XYZ") == canonical_url("https://www.youtube.com/watch?v=XYZ&t=1")
    assert canonical_url("https://news.ycombinator.com/item?id=1") != canonical_url("https://news.ycombinator.com/item?id=2")


def test_homepages_detected():
    assert is_homepage("https://www.reddit.com/")
    assert is_homepage("https://www.reddit.com/r/PowerBI/")
    assert not is_homepage("https://www.reddit.com/r/PowerBI/comments/abc/x/")


def test_dedupe_exact_and_near():
    cands = [Candidate(url="https://a.test/p?utm_source=x", title="Is Power BI worth learning in 2026 honestly?", snippet="", provider="s"),
             Candidate(url="https://a.test/p", title="dup", snippet="", provider="s"),
             Candidate(url="https://b.test/q", title="Is Power BI worth learning in 2026 honestly?", snippet="", provider="s"),
             Candidate(url="https://c.test/z", title="Something else entirely about Tableau", snippet="", provider="s")]
    kept, removed = dedupe(cands)
    assert removed == 2 and len(kept) == 2


def test_rank_prefers_relevant_discussion():
    cands = [Candidate(url="https://reddit.com/r/x/comments/1/a", title="Power BI career worth it with AI", snippet="power bi ai career",
                       provider="s", platform="reddit"),
             Candidate(url="https://shop.test/buy", title="Buy cheap shoes", snippet="shoes sale", provider="s", platform="web")]
    ranked = rank(cands, "Is Power BI worth learning with AI?", [], time_sensitive=False, platform_kind={"reddit": "forum"})
    assert ranked[0][0].platform == "reddit"


def test_diversity_cap_keeps_minority_platforms():
    cands = [(Candidate(url=f"https://reddit.com/r/a/comments/{i}/x", title="t", snippet="", provider="s", platform="reddit"), 1.0 - i * 0.01)
             for i in range(10)]
    cands.append((Candidate(url="https://news.ycombinator.com/item?id=9", title="t", snippet="", provider="s", platform="hackernews"), 0.2))
    chosen = select_diverse(cands, 6, 0.45)
    assert any(c.platform == "hackernews" for c, _ in chosen)


def test_passage_selection_keeps_relevant_text():
    text = "\n\n".join(["Unrelated cooking recipe paragraph with flour and sugar." * 3] * 10 +
                       ["I learned Power BI and it helped my analytics career a lot."])
    out = select_passages(text, tokenize("power bi career"), 400)
    assert "Power BI" in out and len(out) <= 420


# ------------------------------------------------------------- citations
def test_invalid_ids_removed_and_renumbered():
    pool = {"S3": ev("S3", "Power BI is valuable for analysts"), "S7": ev("S7", "AI copilots write DAX")}
    r = validate("Power BI is valuable for analysts [S7]. AI copilots write DAX [S3][S99]. Also [S7, S3].", pool)
    assert "S99" in r.invalid_ids
    assert "[S" not in r.markdown
    assert r.citations[0]["id"] == "S7" and r.citations[0]["n"] == 1
    assert "[1]" in r.markdown and "[2]" in r.markdown


def test_quote_verification():
    pool = {"S1": ev("S1", "I switched to Power BI and honestly it changed my whole career path.")}
    ok = validate('One user said "it changed my whole career path" [S1].', pool)
    bad = validate('One user said "Power BI is completely dead and useless now" [S1].', pool)
    assert ok.quotes_unverified == [] and bad.quotes_unverified


def test_weak_support_flagged_and_snippet_only():
    pool = {"S1": ev("S1", "Tableau dashboards are pretty", access="snippet")}
    r = validate("Kubernetes clusters frequently crash during upgrades in production environments [S1].", pool)
    assert r.weak_claims and r.claims[0].snippet_only


def test_followups_split():
    body, f = split_followups('Answer here [S1].\n<<<FOLLOWUPS>>>\n["One?", "Two?"]')
    assert body == "Answer here [S1]." and f == ["One?", "Two?"]


def test_invented_urls_removed():
    pool = {"S1": ev("S1", "text", url="https://real.test/thread")}
    r = validate("See [this](https://invented.test/x) and https://real.test/thread [S1].", pool)
    assert "invented.test" not in r.markdown and "https://real.test/thread" in r.markdown


def test_corrections_cannot_add_new_sources():
    pool = {"S1": ev("S1", "a"), "S2": ev("S2", "b")}
    r = validate("Claim one about zebras [S1]. Claim two about llamas [S2].", pool)
    weak = r.weak_claims
    fixed = apply_corrections("Claim one about zebras [S1]. Claim two about llamas [S2].", weak,
                              [CorrectionItem(index=0, action="revise", revised="Different claim [S2]."),
                               CorrectionItem(index=1, action="remove")])
    assert "zebras" in fixed            # revision using a NEW source id was refused
    assert "llamas" not in fixed


def test_export_markdown_preserves_links():
    pool = {"S1": ev("S1", "x", url="https://real.test/a", title="Thread A")}
    r = validate("Claim [S1].", pool)
    md = to_markdown_with_sources(r.markdown, r.citations)
    assert "[1] Thread A" in md and "https://real.test/a" in md
