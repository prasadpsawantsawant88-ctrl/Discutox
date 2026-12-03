# Platforms and access

DISCUTOX only uses content that is publicly available through permitted means. Every source records how it was obtained.

| Access label | Meaning |
|---|---|
| Full text | Page or API text retrieved (≥ 1,500 characters for pages, ≥ 400 for API posts) |
| Partial text | Some text retrieved |
| Snippet only | Only the search engine's title and snippet |
| Metadata only | Title/URL without text |
| Restricted | Blocked by login, paywall, `robots.txt` or HTTP 401/403/429/451 |
| Unavailable | Provider or page could not be reached |

The answer prompt is told each source's access level and must not describe more than a snippet says. The Research tab lists retrieval outcomes per run.

## Platform policy (`config/platforms.yaml`)

| Platform | Policy | Notes |
|---|---|---|
| Reddit | indexed (snippet) | Page fetching is not used: Reddit's terms require approved API access for data use. Full comments would need an official API connector with your approved credentials (deferred). |
| Quora, LinkedIn, Glassdoor, AmbitionBox, Indeed, X, Facebook, Instagram, Trustpilot, Tripadvisor, Amazon, Mastodon | indexed | Login walls, anti-scraping terms or reuse restrictions |
| YouTube | indexed | Comments need the official YouTube Data API key (not wired) |
| Hacker News | Algolia API | Stories and comments, full text |
| Stack Exchange | official API | 300 requests/day per IP without a key; set `STACKEXCHANGE_KEY` for more. Searches Stack Overflow by default |
| Lemmy | instance API | Default `https://lemmy.world`, change with `LEMMY_INSTANCE` |
| Bluesky | public AppView `searchPosts` | Has required authentication at times; failures are reported, not hidden |
| GitHub Discussions | GraphQL API | Needs a read-only `GITHUB_TOKEN` |
| DEV, Medium, blogs, niche forums | extract | Fetched only when `robots.txt` allows; otherwise snippet |
| Anything else found by search | extract | Same rules; unknown domains are auto-discovered |

"forums" and "blogs" are discovery pseudo-platforms: the planner can ask for open-web queries aimed at niche communities.

## Search providers

- **SearXNG** (preferred when running): self-hosted metasearch. It aggregates upstream engines, so it can rate-limit or return nothing when upstreams fail; DISCUTOX then tries the next provider.
- **DDGS** (default fallback, no setup): queries public search result pages, one at a time with spacing, and backs off for 90 s after a rate-limit response.
- **Gemini grounding** (off by default): discovers URLs via Google Search grounding. Not assumed free; each call counts as a Gemini request. Grounding redirect links are resolved and replaced by the original URL, or dropped.

Search results are cached for 6 hours and extracted pages for 24 hours.

## What DISCUTOX will not do

Log in to platforms, use your cookies, bypass paywalls, CAPTCHAs or rate limits, ignore `robots.txt`, scrape at volume, or assemble profiles of individual users.
