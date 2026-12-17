<p align="center">
  <img src="docs/images/logo.svg" width="84" alt="oss-radar logo">
</p>

<h1 align="center">oss-radar</h1>

<p align="center">
  A radar for open-source work in the most-starred repositories.<br>
  It lists every active, open-license code repository with 20,000 or more stars, and the free issues waiting in them, typed and ranked, with each project's contribution rules beside them.
</p>

<p align="center">
  <a href="https://a-ryan-1.github.io/oss-radar/"><strong>Live site</strong></a>
  &middot;
  <a href="#try-it-live">Try it live</a>
  &middot;
  <a href="#how-it-works">How it works</a>
  &middot;
  <a href="#run-it-locally">Run locally</a>
  &middot;
  <a href="#deployment">Deployment</a>
</p>

<p align="center">
  <a href="https://a-ryan-1.github.io/oss-radar/"><img src="https://img.shields.io/badge/Try%20it%20live-open-brightgreen" alt="Try it live"></a>
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white" alt="Python 3.11">
  <img src="https://img.shields.io/badge/GitHub%20GraphQL-API-E10098?logo=graphql&logoColor=white" alt="GitHub GraphQL API">
  <img src="https://img.shields.io/badge/GitHub%20Actions-scheduled-2088FF?logo=githubactions&logoColor=white" alt="GitHub Actions">
  <img src="https://img.shields.io/badge/GitHub%20Pages-static%20site-222222?logo=github&logoColor=white" alt="GitHub Pages">
  <img src="https://img.shields.io/badge/JavaScript-no%20build-F7DF1E?logo=javascript&logoColor=black" alt="JavaScript, no build step">
</p>

<p align="center">
  <a href="https://a-ryan-1.github.io/oss-radar/">
    <picture>
      <source media="(prefers-color-scheme: light)" srcset="docs/images/backlog-light.png">
      <img src="docs/images/backlog-dark.png" width="90%" alt="The oss-radar backlog: stats strip, search, type chips, filters and the first issue cards, react at the top">
    </picture>
  </a>
</p>

<p align="center"><sub>The backlog tab of the live site: the most-starred repository first, each card with its type, lane, age, discussion and the repository's rules.</sub></p>

<p align="center"><sub>Last updated: 2026-12-17 &middot; Live on free tiers (GitHub Actions and GitHub Pages)</sub></p>

---

## Contents

- [About](#about)
- [Try it live](#try-it-live)
- [What it does](#what-it-does)
- [Why it exists](#why-it-exists)
- [How it works](#how-it-works)
- [Engineering quality](#engineering-quality)
- [Run it locally](#run-it-locally)
- [Environment variables](#environment-variables)
- [Deployment](#deployment)
- [Status and roadmap](#status-and-roadmap)
- [Credits](#credits)

## About

Finding a worthwhile open-source issue by hand is slow. The famous repositories have thousands of open issues, most already claimed, answered or stale, and each project has its own rules about AI-written text, assignment before work, and sign-offs. Searching by label shows whatever was filed in the last hour and everyone else's competition with it.

oss-radar turns that into a list. It starts from the star-ranked universe of active code repositories, reads each one's open backlog, drops every issue that already has an assignee or a pull request, types what is left (bug, feature, docs, chore), and attaches the repository's contribution rules. It is built for someone who wants to contribute to the biggest projects and to start from the real work, not from a search box. It reads public GitHub data only.

## Try it live

Open **https://a-ryan-1.github.io/oss-radar/**. No login. In the first two minutes:

1. Read the stats strip: how many repositories, free issues, and how much of the universe the last cycle scanned.
2. Press `/`, type a language or a project name, and watch the cards filter.
3. Click the **Bug** chip, then set **Rules** to "Clear to take" to see issues in repositories with no special contribution rules.
4. Switch **Sort** to "Most discussed", or turn on **One per repo** to see the best item of each project.
5. Click any repository name: a sheet opens with its stars, AI policy, build weight, rules and free issues. The address bar keeps your filters, so a view can be shared.

<table>
  <tr>
    <td width="50%"><a href="#what-it-does"><img src="docs/images/universe-dark.png" alt="The universe tab: repositories ranked by stars with a star bar, language and rules"></a><br><sub>The universe: every repository, descending by stars, with its rules.</sub></td>
    <td width="50%"><a href="#how-it-works"><img src="docs/images/repo-dark.png" alt="A repository sheet for vercel/next.js with stars, AI policy, build weight and contribution rules"></a><br><sub>A repository sheet: policy, build weight, rules and its free issues.</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="#what-it-does"><img src="docs/images/mobile-dark.png" width="260" alt="The site at 390 pixels wide, filters in a two-column grid"></a><br><sub>At 390 pixels: filters fold into a grid and cards stack.</sub></td>
    <td width="50%"><a href="#what-it-does"><img src="docs/images/backlog-light.png" alt="The backlog tab in the light theme"></a><br><sub>The light theme, one click away.</sub></td>
  </tr>
</table>

## What it does

- **Star-ranked universe.** Every active (pushed in 60 days), open-license repository with 20,000 or more stars, descending by stars, rebuilt weekly so new repositories join as they cross the line. Lists, tutorials and study repositories are marked as excluded, and a person can veto any exclusion.
  - Searches in star bands, because GitHub search returns at most 1,000 rows per query.
- **Backlog scan.** Open issues with no assignee and no linked or closing pull request, from the 40 most recently updated per repository.
  - Typed as bug, feature, docs or chore from labels and titles, and placed in a lane: WANTED (a help-wanted style label), CONFIRMED-BUG, FEATURE (maintainer-endorsed), AGED, or OPEN.
  - Drops issues claimed in the last 14 days ("I will fix this"), bot-filed issues, questions, tracking and wishlist issues, non-English titles, and dead labels (wontfix, invalid, duplicate, waiting for info).
- **Rules per repository.** AI policy (allowed, disclose, human-written text, banned), assignment-first, CLA or DCO, build weight, platform, and the outside-contributor merge share and median days to merge as information.
  - Only an AI ban or an approved-contributors list without the contributor blocks. Everything else is a rule to follow politely.
- **Fresh feed.** Issues opened in the last 72 hours, scored, every three hours.
- **A frontend** that shows all of it: filter by type, lane, rules and language, search, sort, one per repository, a repository sheet, dark and light themes, shareable URLs.

## Why it exists

The work that matters most to a contributor is in the biggest projects, and the tools that exist (labels, "good first issue" lists) show the same few easy issues to everyone. The first version of this radar only saw issues opened in the last three days, so it never reached the backlog where the real work sits, and repository rules were found one issue at a time, after reading the thread. Rebuilding it around the star-ranked universe, the full backlog and a rules table was the fix. It also taught that every automatic block is a guess: three of the first gates (merge share, merge time, platform) were removed because they hid good repositories for the wrong reasons.

## How it works

```mermaid
flowchart LR
  subgraph Actions["GitHub Actions (scheduled, public data only)"]
    T["radar-trends<br/>weekly"] --> U[("universe.tsv")]
    B["radar-backlog<br/>4 times a day"] --> BL[("backlog.json<br/>backlog.md")]
    G["radar-gates<br/>weekly"] --> GT[("gates.tsv")]
    F["radar-fresh<br/>every 3 hours"] --> L[("latest.json")]
  end
  U --> B
  U --> G
  U & BL & GT & L --> FEED{{"feed branch"}}
  FEED --> SITE["Static site<br/>(GitHub Pages)"]
  FEED --> CLI["Local session tool<br/>(radar_pull.py)"]
```

```mermaid
sequenceDiagram
  participant S as radar-backlog run
  participant GH as GitHub GraphQL
  participant FB as feed branch
  participant W as Browser
  S->>FB: read universe.tsv
  S->>GH: one query per 6 repositories (open issues, assignees, linked PRs, comments)
  GH-->>S: issues
  S->>S: hard filters, type, lane, score
  S->>FB: publish slice, then merge slices into backlog.json
  W->>FB: fetch backlog.json, universe.tsv, gates.tsv
  W->>W: filter, sort and render cards in the page
```

### Filters and lanes

| Step | Rule |
|---|---|
| Hard filters | no assignee; no linked or closing PR, open or merged; author not a bot; not a question; no "I will fix" comment from a non-maintainer in 14 days; no dead label |
| Type | bug, feature, docs, chore, from labels first, then the title |
| WANTED | a help-wanted, good-first-issue or contributions-welcome label |
| CONFIRMED-BUG | a bug a maintainer labelled confirmed or replied to |
| FEATURE | a feature a maintainer endorsed |
| AGED | 30 days or older, active in the last 180, a bug or a feature with 3 or more reactions or comments |
| Score | type weight, lane weight, a maintainer reply, reactions, discussion; the global top 60 is ordered by score band, then stars |

### Tech stack

| Part | Choice |
|---|---|
| Producers | Python 3.11 standard library, the `gh` CLI for GraphQL and search |
| Schedule and hosting of the data | GitHub Actions, files on a `feed` branch |
| Frontend | plain HTML, CSS and JavaScript, no build step, no framework |
| Site hosting | GitHub Pages from `main` and `/docs` |
| Data format | TSV and JSON, public, readable by anyone |

### Design decisions

1. **Files on a branch, not a database or a server.** The producers commit their output to the `feed` branch and the site reads it from `raw.githubusercontent.com`. Cost is zero and there is nothing to keep running; the trade-off is that data is only as fresh as the last run and the browser downloads the whole backlog file (about 1 MB).
2. **Slices instead of one big scan.** Each backlog run scans a quarter of the universe, and four runs a day cover all of it. It keeps every run near five minutes and well under the 5,000 GraphQL points an hour; the trade-off is that the merged backlog mixes slices up to a few days apart, and slices older than three days are dropped.
3. **One batched query per six repositories.** An aliased GraphQL query reads several repositories at once, which is far cheaper than the search API. The trade-off is a heavier response and a floor of 300 remaining points below which a run stops itself.
4. **Rules are information, not walls.** A repository with a low merge share or a CLA is still shown; only an explicit AI ban or an approved-contributors list excludes it. The trade-off is more repositories that need patience, accepted on purpose.
5. **Text is inserted as text.** Issue titles come from strangers. The frontend builds the page with DOM calls and `textContent` only, and opens only links that start with `https://github.com/`.

<details>
<summary>Project structure</summary>

```
docs/            the frontend (index.html, style.css, app.js) and docs/images
scripts/         universe.py, backlog.py, gates.py, fresh_feed.py (the producers)
universe-exclude.tsv   repositories marked as lists or non-code
profile.json     settings for the fresh feed (seeds, filters, labels)
.github/         the four scheduled workflows
(feed branch)    universe.tsv, backlog.json, backlog.md, gates.tsv, latest.json, archive/
```

</details>

## Engineering quality

There is no automated test suite yet. The producers are checked by running them and reading their output.

| Check | What it covers | Result |
|---|---|---|
| Universe run on GitHub Actions | search in star bands, classification, publish | passed in 2 min 23 s, 2026-12-17 |
| Backlog run on GitHub Actions | one slice: 304 of 1,215 repositories | passed in about 5 min, 775 issues kept, 2026-12-17 |
| Gates run on GitHub Actions | 1,229 repositories, policy files and merge history | passed in 12 min 39 s, 2026-12-17 |
| Frontend | rendered at 1440 and 390 pixels, dark and light, universe tab and repository sheet | checked by screenshots, 2026-12-17 |

- **Security:** workflows run on `schedule` and `workflow_dispatch` only, with the least permissions they need, a concurrency lock and a timeout; one token (the workflow's own); a floor of 300 GraphQL points; only public data is read or written; a failed run leaves the previous output in place. See [SECURITY.md](SECURITY.md).
- **Privacy rule:** this repository is public, so only repository names, issue numbers, titles, counts and timestamps go in, never a private note or a verdict in words.
- **Commands:** `python3 scripts/universe.py --out /tmp`, `python3 scripts/backlog.py --feed /tmp/feed --slice 0 --of 40 --limit 31`, `python3 scripts/gates.py --feed /tmp/feed --limit 40`.

## Run it locally

Prerequisites: Python 3.11 or newer, and the [GitHub CLI](https://cli.github.com/) logged in (`gh auth login`). Any account works; only public data is read.

```bash
git clone https://github.com/A-RYAN-1/oss-radar.git
cd oss-radar
mkdir -p /tmp/feed
python3 scripts/universe.py --out /tmp/feed          # about 3 minutes
python3 scripts/backlog.py --feed /tmp/feed --slice 0 --of 40 --limit 31
python3 scripts/backlog.py --feed /tmp/feed --merge
python3 scripts/gates.py --feed /tmp/feed --limit 40
```

Ready check: `head /tmp/feed/backlog.md` shows a ranked table, and `wc -l /tmp/feed/universe.tsv` is over 1,000.

To view the site, run `python3 -m http.server 8000 --directory docs` and open http://localhost:8000. It reads the published feed, so it works without the local files.

<details>
<summary>On Windows</summary>

Use Git Bash. The commands are the same; use `C:/Temp/feed` or any folder in place of `/tmp/feed` if you prefer.

</details>

## Environment variables

| Name | What it is | Needed when |
|---|---|---|
| `GH_TOKEN` | a GitHub token for the GraphQL and search calls | in Actions it is the workflow's own `github.token`; locally the `gh` login is used and no variable is needed |

No secret is stored in the repository.

## Deployment

| Part | Where it runs | How it updates |
|---|---|---|
| Producers | GitHub Actions in this repository | on schedule: `radar-fresh` every 3 hours, `radar-backlog` at 01:25, 07:25, 13:25 and 19:25 UTC, `radar-trends` Mondays, `radar-gates` Tuesdays; each can be started by hand with `workflow_dispatch` |
| Data | the `feed` branch | each run commits its output; the previous output stays if a run fails |
| Site | GitHub Pages, `main` branch, `/docs` folder | a merge to `main` that touches `docs/` redeploys it |

- **Live URL:** https://a-ryan-1.github.io/oss-radar/
- **Variables a host needs:** none beyond the workflow token.
- **Free-tier limits you may notice (checked 2026-12-17):** GitHub search allows about 30 calls a minute and GraphQL 5,000 points an hour, so the producers pace themselves; public repositories get free Actions minutes. The site is static, so it has no cold start.

<details>
<summary>Setting up the Pages site</summary>

In the repository settings, Pages, choose the `main` branch and the `/docs` folder. The workflows need `contents: write` to publish to the `feed` branch.

</details>

## Status and roadmap

Live on free tiers, 2026-12-17.

**Known limitations**
- Each backlog run reads only the 40 most recently updated open issues of a repository, so an old, quiet issue in a very busy repository can be missed.
- The type and lane come from labels and titles, so a repository with no labels gets more issues in OPEN.
- Rules are read from the policy files by pattern; an unusual wording can be classed as allowed when it is not. Read the repository's own policy before contributing.
- There are no automated tests yet.

**Planned**
- [ ] A lane for rising repositories under 20,000 stars, by recent star gain
- [ ] Unit tests for the classifier and the gate patterns
- [ ] Per-repository pages with the full backlog, not only the top items
- [ ] A funnel report: how many issues each filter removes

## Credits

Designed and built by Aryan Deshmukh ([A-RYAN-1](https://github.com/A-RYAN-1)): the producers, the gate rules and the frontend. The source is visible but not open-licensed: see [LICENSE](LICENSE). Contributions and issues are welcome under [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).
