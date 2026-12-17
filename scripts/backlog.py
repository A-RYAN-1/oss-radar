#!/usr/bin/env python3
"""Backlog scan: open, free, typed issues in the star-ranked universe (universe.tsv, class code).

One aliased GraphQL query reads several repos. Hard filters: no assignee, no linked or closing PR
(open or merged), author not a bot, not a question or support issue, no "I will fix" comment from a
non-maintainer in 14 days, no waiting-for-info label. Each issue gets a type (bug, feature, docs,
chore) and a lane (WANTED, CONFIRMED-BUG, FEATURE, AGED, OPEN). Public data only.

  backlog.py --feed DIR --slice K --of N     scan slice K of N, write DIR/backlog/slice-K.json
  backlog.py --feed DIR --merge              merge fresh slices into DIR/backlog.json and backlog.md
"""
import argparse, datetime as dt, json, math, re, subprocess, sys, time
from pathlib import Path

T0 = time.time()
BOT = re.compile(r"(\[bot\]$|-bot$|^dependabot|^renovate|^github-actions|^copilot)", re.I)
TYPES = [
    ("question", re.compile(r"question|support|help-needed-user|usage|discussion|\bask\b", re.I)),
    ("docs", re.compile(r"\bdocs?\b|documentation", re.I)),
    ("bug", re.compile(r"\bbug\b|kind/bug|type: ?bug|regression|crash|defect|incorrect|broken", re.I)),
    ("feature", re.compile(r"enhancement|feature|kind/feature|type: ?feature|improvement|proposal accepted", re.I)),
    ("chore", re.compile(r"chore|refactor|cleanup|tech.?debt|ci\b|dependenc|test|lint|maintenance", re.I)),
]
TITLE_BUG = re.compile(r"^\s*(\[?bug\]?|fix|crash|error|fails?|regression)\b|doesn'?t work|not working|throws|panic|segfault", re.I)
TITLE_FEAT = re.compile(r"^\s*(\[?(feat|feature|request|enhancement)\]?|add|support|allow|implement)\b", re.I)
BLOCK = re.compile(r"needs.?(info|repro|triage)|waiting|blocked|wontfix|invalid|duplicate|stale|rfc|design|discussion|"
                   r"won'?t.?fix|on.?hold|upstream|external", re.I)
WANTED = re.compile(r"help.?wanted|good.?first|contributions?.?welcome|up.?for.?grabs|accepting.?prs?|pr.?welcome", re.I)
CONFIRMED = re.compile(r"confirmed|accepted|reproduced|verified|triaged|priority|\bp[0-2]\b|severity", re.I)
CLAIM = re.compile(r"i('| wi)?ll (fix|take|work|do|try|submit|open|send)|can i (work|take|pick|fix)|working on (this|it)|"
                   r"i('| a)m on it|i would like to (fix|work|take)|assign (this )?to me|i can (fix|take|work)", re.I)
META = re.compile(r"roadmap|tracking|meta[- ]?issue|megathread|discussion area|development plan|\bplan\b|\bepic\b|release notes|weekly|\\bmeta\\b|looking for (maintainers?|contributors?|help)|showcase|feature requests?$|wish ?list|\[?rfc\]?", re.I)
MAINT = {"OWNER", "MEMBER", "COLLABORATOR"}


def log(*a):
    print(f"[{time.time() - T0:5.1f}s]", *a, file=sys.stderr, flush=True)


def gql(query, timeout=90):
    p = subprocess.run(["gh", "api", "graphql", "-f", "query=" + query], capture_output=True, text=True, timeout=timeout)
    out = p.stdout.strip()
    if not out:
        raise RuntimeError("graphql: " + p.stderr.strip()[:300])
    d = json.loads(out)
    if d.get("data") is None:
        raise RuntimeError("graphql: " + json.dumps(d)[:300])
    return d["data"]


def budget():
    return gql("query{rateLimit{remaining resetAt}}")["rateLimit"]


def classify(labels, title):
    low = [l.lower() for l in labels]
    for t, rx in TYPES:
        if any(rx.search(l) for l in low):
            return t
    if TITLE_BUG.search(title):
        return "bug"
    if TITLE_FEAT.search(title):
        return "feature"
    return "other"


def query_repos(repos, per):
    parts = []
    for j, r in enumerate(repos):
        o, n = r.split("/", 1)
        parts.append(
            f'r{j}: repository(owner:{json.dumps(o)}, name:{json.dumps(n)}) {{ nameWithOwner stargazerCount '
            f'issues(first:{per}, states:OPEN, orderBy:{{field:UPDATED_AT, direction:DESC}}) {{ nodes {{ '
            f'number title url createdAt updatedAt authorAssociation author {{ login __typename }} '
            f'assignees(first:1) {{ totalCount }} labels(first:10) {{ nodes {{ name }} }} '
            f'reactions {{ totalCount }} comments(last:4) {{ totalCount nodes {{ createdAt body authorAssociation author {{ login }} }} }} '
            f'closedByPullRequestsReferences(first:1, includeClosedPrs:true) {{ totalCount }} '
            f'timelineItems(first:10, itemTypes:[CROSS_REFERENCED_EVENT, CONNECTED_EVENT]) {{ nodes {{ __typename '
            f'... on CrossReferencedEvent {{ willCloseTarget source {{ __typename ... on PullRequest {{ state merged }} }} }} '
            f'... on ConnectedEvent {{ subject {{ __typename ... on PullRequest {{ state merged }} }} }} }} }} }} }} }}')
    return gql("query{" + " ".join(parts) + "}")


def evaluate(repo, stars, it, now):
    """Return a lead dict, or None when a hard filter drops the issue."""
    if (it["assignees"] or {}).get("totalCount"):
        return None
    au = it.get("author") or {}
    if BOT.search(au.get("login") or "") or au.get("__typename") == "Bot":
        return None
    if (it["closedByPullRequestsReferences"] or {}).get("totalCount"):
        return None
    for ev in (it["timelineItems"]["nodes"] or []):
        if not ev:
            continue
        pr = ev.get("source") if ev["__typename"] == "CrossReferencedEvent" else ev.get("subject")
        if pr and pr.get("__typename") == "PullRequest" and (pr.get("state") == "OPEN" or pr.get("merged")) \
                and (ev["__typename"] == "ConnectedEvent" or ev.get("willCloseTarget")):
            return None
    labels = [n["name"] for n in it["labels"]["nodes"] if n]
    if any(BLOCK.search(l) for l in labels):
        return None
    typ = classify(labels, it["title"])
    title = it["title"]
    if typ == "question" or META.search(title):
        return None
    if sum(ord(ch) > 127 for ch in title) > 0.25 * max(len(title), 1):
        return None  # not English: we cannot review or answer it well
    created = dt.datetime.fromisoformat(it["createdAt"].rstrip("Z"))
    updated = dt.datetime.fromisoformat(it["updatedAt"].rstrip("Z"))
    age = (now - created).days
    maint_reply = False
    for c in it["comments"]["nodes"] or []:
        if not c:
            continue
        cd = dt.datetime.fromisoformat(c["createdAt"].rstrip("Z"))
        if c["authorAssociation"] in MAINT:
            maint_reply = True
        elif CLAIM.search(c["body"] or "") and (now - cd).days <= 14:
            return None
    wanted = any(WANTED.search(l) for l in labels)
    if typ == "other" and not wanted:
        return None
    confirmed = any(CONFIRMED.search(l) for l in labels)
    if wanted:
        lane = "WANTED"
    elif typ == "bug" and (confirmed or maint_reply):
        lane = "CONFIRMED-BUG"
    elif typ == "feature" and (confirmed or maint_reply):
        lane = "FEATURE"
    elif age >= 30 and (now - updated).days <= 180 and (typ == "bug" or (
            typ == "feature" and (it["reactions"]["totalCount"] >= 3 or it["comments"]["totalCount"] >= 3))):
        lane = "AGED"  # an old feature nobody reacted to or discussed is a wish, not a lead
    else:
        lane = "OPEN"
    tw = {"feature": 3.0, "bug": 3.0, "chore": 1.0, "docs": 0.5, "other": 1.0}[typ]
    lw = {"WANTED": 3, "CONFIRMED-BUG": 3, "FEATURE": 3, "AGED": 1.5, "OPEN": 0}[lane]
    score = round(tw + lw + (1.5 if maint_reply else 0) + min(it["reactions"]["totalCount"], 20) / 5
                  + min(it["comments"]["totalCount"], 10) / 10 - (1 if age > 365 else 0), 2)
    return {"repo": repo, "stars": stars, "number": it["number"], "title": it["title"][:140], "url": it["url"],
            "type": typ, "lane": lane, "labels": labels[:6], "age_days": age, "reactions": it["reactions"]["totalCount"],
            "comments": it["comments"]["totalCount"], "maintainer_replied": maint_reply, "score": score}


def universe(feed):
    rows = []
    for l in (feed / "universe.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        f = l.split("\t")
        if f[7] == "code" and f[3] == "yes":
            rows.append((f[0], int(f[1])))
    return sorted(rows, key=lambda r: -r[1])


def scan(feed, k, n, limit, per, chunk):
    rows = universe(feed)
    mine = [r for i, r in enumerate(rows) if i % n == k][:limit]
    now = dt.datetime.utcnow()
    leads, scanned = [], 0
    for i in range(0, len(mine), chunk):
        if int(budget()["remaining"]) < 400:
            log("budget floor reached, stopping this slice")
            break
        part = mine[i:i + chunk]
        try:
            d = query_repos([r for r, _ in part], per)
        except Exception as e:
            log("chunk failed", str(e)[:150])
            continue
        for j, (repo, stars) in enumerate(part):
            x = d.get(f"r{j}")
            if not x:
                continue
            scanned += 1
            found = [e for e in (evaluate(repo, stars, it, now) for it in x["issues"]["nodes"] if it) if e]
            found.sort(key=lambda e: -e["score"])
            leads += found[:5]
        log(f"scanned {scanned}/{len(mine)} repos, {len(leads)} leads")
    if scanned < max(1, len(mine) // 2):
        raise RuntimeError(f"only {scanned} of {len(mine)} repos scanned, keeping the old slice")
    out = feed / "backlog"
    out.mkdir(exist_ok=True)
    (out / f"slice-{k}.json").write_text(json.dumps({"at": now.isoformat() + "Z", "slice": k, "of": n,
                                                     "scanned": scanned, "repos": len(mine), "leads": leads}), encoding="utf-8")
    log(f"slice {k}/{n}: {scanned} repos, {len(leads)} leads")


def merge(feed, top):
    now = dt.datetime.utcnow()
    leads, scanned, total = [], 0, len(universe(feed))
    for f in sorted((feed / "backlog").glob("slice-*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if (now - dt.datetime.fromisoformat(d["at"].rstrip("Z"))).days > 3:
            continue
        leads += d["leads"]
        scanned += d["scanned"]
    leads.sort(key=lambda e: (-int(e["score"] // 2), -e["stars"], -e["score"]))
    glob = leads[:top]
    (feed / "backlog.json").write_text(json.dumps({"at": now.isoformat() + "Z", "coverage": f"{scanned}/{total}",
                                                   "top": glob, "all": leads}), encoding="utf-8")
    md = [f"# Backlog top {len(glob)} (coverage {scanned}/{total} universe repos, {now:%Y-%m-%d})", "",
          "| stars | repo | issue | type | lane | score |", "|---|---|---|---|---|---|"]
    for e in glob:
        md.append(f"| {e['stars']} | {e['repo']} | [#{e['number']}]({e['url']}) {e['title'][:70].replace('|', '/')} | "
                  f"{e['type']} | {e['lane']} | {e['score']} |")
    (feed / "backlog.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    log(f"merged: coverage {scanned}/{total}, {len(leads)} leads, top {len(glob)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--feed", required=True)
    ap.add_argument("--slice", type=int, default=0)
    ap.add_argument("--of", type=int, default=4)
    ap.add_argument("--limit", type=int, default=10000)
    ap.add_argument("--per", type=int, default=40, help="open issues read per repo (most recently updated)")
    ap.add_argument("--chunk", type=int, default=6)
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--top", type=int, default=60)
    a = ap.parse_args()
    feed = Path(a.feed)
    if a.merge:
        merge(feed, a.top)
    else:
        scan(feed, a.slice, a.of, a.limit, a.per, a.chunk)


if __name__ == "__main__":
    main()
