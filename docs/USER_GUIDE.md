# User guide

## First run

1. Run `setup.bat`, paste your Gemini key when asked (or skip and add it in **Settings**).
2. Run `start.bat`. The browser opens DISCUTOX.
3. Type a question and press **Enter** (Shift+Enter for a new line).

Keyboard: **/** focuses the question box, **Ctrl+K** starts a new research.

## Asking good questions

DISCUTOX works best on questions about experiences and opinions: *"What do owners say about the Tata Nexon EV's real-world range?"*, *"What is it like to work at Zoho as a fresher?"*, *"Should I learn Power BI or Tableau?"*. Mention a country if it matters. You do not need to pick a category; it is detected automatically.

## Depth

- **Quick** – a fast answer from up to 8 sources (about 2–4 Gemini requests).
- **Deep** – up to 20 sources, adds theme/disagreement analysis and can run one extra targeted search when evidence is thin.
- **Comprehensive** – up to 40 sources and two extra search rounds.

## Filters

Open **Filters** under the question box: click a platform once to include only it, again to exclude it, a third time to reset. Set a date range, a geography, an answer length, or *Firsthand experiences only* (a heuristic that keeps sources written in the first person).

## Reading an answer

- Numbers like **1** after a sentence are citations. Hover (or tab to) one to preview the source; click to open the original discussion.
- **Sources** tab: every source used, with platform, date, access level and flags (*firsthand*, *possibly promotional*, *possible prompt-injection text*). *Snippet only* means DISCUTOX only saw the search snippet.
- **Analytics** tab: counts computed from the retrieved sources (platform mix, access, dates, sentiment estimate, themes). Hidden when there are fewer than 5 sources. This is a sample, not a survey.
- **Research** tab: exactly what happened: queries, providers, models used per step, fallbacks, tokens, citation checks and limitations.

## Going further

- **Follow up** by typing in the box. DISCUTOX reuses the evidence it already has when it can (cheaper, faster) and searches again when it needs to.
- **Expand research** finds additional, different discussions on the same topic.
- **Challenge this answer** searches specifically for disagreement and tells you whether the answer still holds.
- **Compare topics** (sidebar) sets up a side-by-side comparison.

## Saving and exporting

Conversations are saved automatically. Use the **⋯** menu to rename, pin (moves to *Saved*) or delete. Export buttons under each answer download Markdown (with source links), a CSV of sources, or JSON. **PDF** opens your browser's print dialog with a clean print layout.

## Costs and limits

The header shows **Free mode** when Zero-Cost Mode is on. **Usage** in the sidebar shows today's Gemini requests against your daily budget, broken down by model, step and prompt. Google's free quotas reset at midnight Pacific time.
