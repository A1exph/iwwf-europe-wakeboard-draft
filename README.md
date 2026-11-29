# IWWF Europe Wakeboard Council — website draft

Draft of the IWWF Europe Wakeboard Council website (Wakeboard Europe), shared for review by Council colleagues.
Sample content is marked **Sample**. The page is hidden from search engines (noindex).

## How to give feedback
See the **[review guide](REVIEW_GUIDE.md)**: what is on the website and how to leave a comment.

- Open **Issues → New issue**, describe the section and the change you want. Screenshots are welcome.
- Or edit a file directly on GitHub (pencil icon) and propose the change; it will be reviewed before publishing.

## What is here
- `site/` — the published website (current version only).
- `site/data/ranking.json` — European boat wakeboard ranking (Open Men, Open Ladies, Confederation Europe)
  from [IWWF EMS](https://ems.iwwf.sport/RankingList/ComputeRankingList?disciplineId=8).
- `tools/update_ranking.py` — ranking update script. It rejects any athlete from a non-European federation.
- `.github/workflows/pages.yml` — publishes the site and updates the ranking every day at 05:00 UTC.
  To update right away: **Actions → Publish site → Run workflow**.
