#!/usr/bin/env python3
"""Fresh-lead producer: public data only, writes feed/latest.json and feed/latest.md.

Stages (RADAR-PLAN section 3): candidates from the GitHub events dataset, repo facts and
linked-PR checks through GraphQL (the `gh` CLI, any token), hard filters, enrichment of the
shortlist, score. Every network step has a timeout; a failed stage leaves the old feed alone.
"""
import urllib.error, argparse, datetime as dt, json, math, os, re, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CH = "https://play.clickhouse.com/?user=play"
BOT = re.compile(r"(\[bot\]$|-bot$|^dependabot|^renovate|^github-actions)", re.I)
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:5.1f}s]", *a, file=sys.stderr, flush=True)


def ch(sql, timeout=90):
    req = urllib.request.Request(CH, data=(sql + " FORMAT JSONEachRow").encode())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return [json.loads(l) for l in r.read().decode().splitlines() if l.strip()]
    except urllib.error.HTTPError as e:
        raise RuntimeError("clickhouse: " + e.read().decode()[:400])


def gql(query, timeout=60):
    p = subprocess.run(["gh", "api", "graphql", "-f", "query=" + query], capture_output=True, text=True, timeout=timeout)
    out = p.stdout.strip()
    if not out:
        raise RuntimeError("graphql: " + p.stderr.strip()[:300])
    d = json.loads(out)
    if "data" not in d or d["data"] is None:
        raise RuntimeError("graphql: " + json.dumps(d)[:300])
    return d["data"]


def sq(s):
    return json.dumps(s)


def candidates(profile, hours):
    lb = profile["labels"]
    wanted = [x.lower() for x in lb["wanted"]]
    good = [x.lower() for x in lb["kind_good"]]
    avoid = [x.lower() for x in lb["avoid"]]
    f = profile["filters"]
    sql = f"""
SELECT repo_name, number, any(title) AS title, argMax(labels, created_at) AS lbl,
       argMax(comments, created_at) AS cmt, argMax(actor_login, created_at) AS actor,
       argMax(author_association, created_at) AS assoc, min(created_at) AS first_seen, max(created_at) AS last_seen,
       maxIf(created_at, action = 'opened') AS opened_at
FROM github_events
WHERE event_type = 'IssuesEvent' AND created_at > now() - INTERVAL {int(hours)} HOUR
  AND action IN ('opened','labeled','reopened')
GROUP BY repo_name, number
HAVING argMax(state, created_at) = 'open' AND argMax(assignee, created_at) = ''
   AND cmt <= {int(f['max_comments'])}"""
    rows = ch(sql)
    log("dataset rows", len(rows))
    out = []
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    for r in rows:
        labels = [x.lower() for x in r["lbl"]]
        if BOT.search(r["actor"] or ""):
            continue
        if any(a in l for l in labels for a in avoid):
            continue
        age_h = (now - dt.datetime.fromisoformat(r["last_seen"])).total_seconds() / 3600
        is_wanted = any(w in labels for w in wanted)
        is_good = any(g in labels for g in good)
        if not is_wanted and age_h > f["fresh_hours"]:
            continue  # only help-wanted style issues keep the longer wanted_hours window
        unlabeled_fresh = not labels and age_h <= f["unlabeled_fresh_hours"]
        if not (is_wanted or is_good or unlabeled_fresh):
            continue
        r["lane_hint"] = "wanted" if is_wanted else ("kind" if is_good else "unlabeled")
        out.append(r)
    log("candidates after label filter", len(out))
    return out


def repo_facts(repos, cache_path, ttl_days=7):
    cache = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text())
        except Exception:
            cache = {}
    now = time.time()
    need = [r for r in repos if r not in cache or now - cache[r].get("at", 0) > ttl_days * 86400
            or ("topics" not in cache[r] and cache[r].get("stars", 0) >= 1000)]  # refill entries from before createdAt was read
    log("repo facts: cached", len(repos) - len(need), "to fetch", len(need))
    for i in range(0, len(need), 40):
        chunk = need[i:i + 40]
        parts = []
        for j, r in enumerate(chunk):
            o, n = r.split("/", 1)
            parts.append(f"r{j}: repository(owner:{sq(o)}, name:{sq(n)}) {{ stargazerCount isArchived isFork "
                         f"licenseInfo {{ spdxId }} primaryLanguage {{ name }} hasIssuesEnabled createdAt repositoryTopics(first:12) {{ nodes {{ topic {{ name }} }} }} }}")
        try:
            d = gql("query{" + " ".join(parts) + "}")
        except Exception as e:
            # a missing repo makes the whole alias set partial; retry each alone is too costly, mark and go on
            log("repo facts chunk failed", str(e)[:120])
            continue
        for j, r in enumerate(chunk):
            x = d.get(f"r{j}")
            if not x:
                cache[r] = {"at": now, "stars": 0, "gone": True}
                continue
            lic = (x.get("licenseInfo") or {}).get("spdxId")
            cache[r] = {"at": now, "stars": x["stargazerCount"], "archived": x["isArchived"], "fork": x["isFork"],
                        "license": lic, "lang": (x.get("primaryLanguage") or {}).get("name"),
                        "issues": x["hasIssuesEnabled"], "created": x.get("createdAt"),
                        "topics": [n["topic"]["name"] for n in (x.get("repositoryTopics") or {}).get("nodes", [])]}
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache))
    return cache


def issue_checks(items):
    """Fresh state of each issue plus linked PRs. items: list of dicts with repo, number."""
    res = {}
    for i in range(0, len(items), 25):
        chunk = items[i:i + 25]
        parts = []
        for j, it in enumerate(chunk):
            o, n = it["repo_name"].split("/", 1)
            parts.append(
                f"i{j}: repository(owner:{sq(o)}, name:{sq(n)}) {{ issue(number:{it['number']}) {{ state createdAt updatedAt "
                f"title body comments {{ totalCount }} assignees(first:1) {{ totalCount }} "
                f"author {{ login __typename }} authorAssociation labels(first:12) {{ nodes {{ name }} }} "
                f"timelineItems(first:40, itemTypes:[CROSS_REFERENCED_EVENT, CONNECTED_EVENT]) {{ nodes {{ "
                f"__typename ... on CrossReferencedEvent {{ willCloseTarget source {{ __typename ... on PullRequest {{ state merged }} }} }} "
                f"... on ConnectedEvent {{ subject {{ __typename ... on PullRequest {{ state merged }} }} }} }} }} }} }}")
        try:
            d = gql("query{" + " ".join(parts) + "}", timeout=90)
        except Exception as e:
            log("issue check chunk failed", str(e)[:120])
            continue
        for j, it in enumerate(chunk):
            x = (d.get(f"i{j}") or {}).get("issue")
            if x:
                res[(it["repo_name"], it["number"])] = x
    return res


def linked_pr(issue):
    for n in issue["timelineItems"]["nodes"]:
        if n["__typename"] == "CrossReferencedEvent":
            s = n.get("source") or {}
            if s.get("__typename") == "PullRequest" and (s["state"] == "OPEN" or s.get("merged")):
                return "open-or-merged PR referenced"
        elif n["__typename"] == "ConnectedEvent":
            s = n.get("subject") or {}
            if s.get("__typename") == "PullRequest" and (s["state"] == "OPEN" or s.get("merged")):
                return "PR connected"
    return None


def outside_share(repo):
    o, n = repo.split("/", 1)
    q = (f"query{{ repository(owner:{sq(o)}, name:{sq(n)}) {{ pullRequests(states:MERGED, last:40) {{ nodes "
         f"{{ authorAssociation author {{ login }} }} }} }} }}")
    try:
        nodes = gql(q)["repository"]["pullRequests"]["nodes"]
    except Exception:
        return None, None
    if not nodes:
        return 0.0, 0
    out = [x for x in nodes if x["authorAssociation"] in ("NONE", "FIRST_TIME_CONTRIBUTOR", "FIRST_TIMER", "CONTRIBUTOR")
           and not BOT.search((x.get("author") or {}).get("login") or "")]
    return len(out) / len(nodes), len({(x.get("author") or {}).get("login") for x in out})


OSI_BAD = {None, "NOASSERTION", "OTHER"}


# domain, not language (2026-12-07): the golden rule asks for tools everyday developers use
DEV_TOPICS = {"kubernetes", "k8s", "cncf", "devops", "observability", "prometheus", "grafana", "opentelemetry", "database", "sql",
              "postgresql", "mysql", "orm", "api", "rest-api", "graphql", "grpc", "sdk", "library", "framework", "web-framework",
              "cli", "http", "security", "terraform", "docker", "helm", "ci-cd", "cloud-native", "microservices", "testing",
              "payments", "fintech", "react", "nextjs", "rails", "golang", "go", "developer-tools", "devtools", "linter", "compiler",
              "bundler", "package-manager", "gitops", "service-mesh", "message-queue", "kafka", "redis"}
CONSUMER_TOPICS = {"game", "games", "emulator", "anime", "manga", "music", "music-player", "wallpaper", "dotfiles", "ricing", "hyprland",
                   "minecraft", "android-app", "media-player", "downloader", "youtube", "torrent", "self-hosted-media", "chatbot",
                   "android", "gnome", "kde", "waifu", "discord-bot", "telegram-bot", "launcher", "archlinux", "linux-distribution", "gamedev", "godot", "roguelike"}
DEP_BUMP = re.compile(r"^(\[[^\]]*\]\s*)?(update|bump|upgrade)\b.*\bfrom\b.*\bto\b", re.I)
CONTENT = re.compile(r"\badd (a )?new\b|\badd more\b|\btranslation\b|\btypo\b", re.I)


def non_english(title):
    letters = [ch for ch in title if ch.isalpha()]
    return bool(letters) and sum(ord(ch) > 0x2E80 for ch in letters) / len(letters) > 0.3


def repo_age_days(lead):
    try:
        return (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(lead["repo_created"].replace("Z", "+00:00"))).days
    except Exception:
        return None


def score(lead, f, known=frozenset()):
    s = 0.0
    parts = {}
    age = lead["age_hours"]
    parts["fresh"] = 3.0 if age <= 6 else 2.5 if age <= 24 else 2.0 if age <= 72 else 1.5
    parts["quiet"] = {0: 2.0, 1: 1.0, 2: 0.5}.get(lead["comments"], 0.0)
    parts["stars"] = round(min(3.0, max(0.0, math.log10(max(lead["stars"], 1)) - 2.5)), 2)
    if lead.get("outside_share") is not None:
        parts["outside"] = round(min(2.0, lead["outside_share"] * 4), 2)
    lb = [x.lower() for x in lead["labels"]]
    parts["kind"] = 1.5 if any(k in lb for k in ("bug", "kind/bug")) else 1.5 if any(k in " ".join(lb) for k in ("enhancement", "feature")) else 0.0
    parts["wanted"] = 1.0 if lead["lane_hint"] == "wanted" else 0.0
    parts["repro"] = 1.0 if lead.get("has_repro") else 0.0
    parts["body"] = 0.5 if lead.get("body_len", 0) >= 200 else -1.0
    # fit without any language rule (2026-12-07): known good repos up, star-inflated young repos, content-only
    # issues and non-English titles down
    parts["fit"] = 3.0 if lead["repo_name"].lower() in known else 0.0
    tp = {t.lower() for t in lead.get("topics", [])}
    if tp & DEV_TOPICS:
        parts["dev_topic"] = 2.5
    if tp & CONSUMER_TOPICS and not tp & DEV_TOPICS:
        parts["consumer_topic"] = -2.5
    age_d = repo_age_days(lead)
    if age_d is not None and age_d < 180 and lead["stars"] >= 5000 and (lead.get("outside_authors") or 0) < 8:
        parts["young_hype"] = -2.0
    if CONTENT.search(lead["title"]) and (lead["lane_hint"] == "wanted" or "hacktoberfest" in " ".join(lb)
                                          or "good first issue" in lead["title"].lower()):
        parts["content_only"] = -3.0
    if DEP_BUMP.search(lead["title"]):
        parts["dep_bump"] = -3.0
    if non_english(lead["title"]):
        parts["non_english"] = -3.0
    lead["score_parts"] = parts
    return round(sum(parts.values()), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=str(ROOT / "profile.json"))
    ap.add_argument("--out", default=str(ROOT / "feed"))
    ap.add_argument("--hours", type=int)
    ap.add_argument("--top", type=int, default=70)
    ap.add_argument("--dry", action="store_true", help="print the summary, write nothing")
    a = ap.parse_args()
    prof = json.loads(Path(a.profile).read_text())
    f = prof["filters"]
    hours = a.hours or f["fresh_hours"]
    strict = set(prof.get("strict_policy_repos", []))
    known = set()
    for a_ in prof.get("areas", {}).values():
        known.update(x.lower() for x in a_.get("seeds", []))
    for key in ("flagships", "anchors"):
        v = prof.get(key) or []
        known.update(x.lower() for x in (v if isinstance(v, list) else v.keys()))

    cands = candidates(prof, max(hours, f.get("wanted_hours", hours)))
    repos = sorted({c["repo_name"] for c in cands})
    facts = repo_facts(repos, Path(a.out) / "cache" / "repo_facts.json")
    floor = f["min_stars_exception"]
    funnel = {"dataset": len(cands)}
    keep = []
    for c in cands:
        x = facts.get(c["repo_name"]) or {}
        if x.get("gone") or x.get("archived") or x.get("fork") or not x.get("issues", True):
            continue
        if x.get("stars", 0) < floor or x.get("license") in OSI_BAD:
            continue
        c["stars"], c["lang"], c["license"] = x["stars"], x.get("lang"), x["license"]
        c["repo_created"] = x.get("created")
        c["topics"] = x.get("topics") or []
        keep.append(c)
    funnel["repo_ok_stars_license"] = len(keep)
    log("after repo filters", len(keep))
    # cheap pre-rank before the per-issue calls: newest first, bigger repos first
    keep.sort(key=lambda c: (-min(c["stars"], 100000) / 100000 - (0 if c["last_seen"] > "" else 0), c["last_seen"]), reverse=False)
    keep = sorted(keep, key=lambda c: (c["last_seen"], c["stars"]), reverse=True)[:400]
    chk = issue_checks(keep)
    funnel["checked"] = len(chk)
    leads = []
    now = dt.datetime.now(dt.timezone.utc)
    for c in keep:
        x = chk.get((c["repo_name"], c["number"]))
        if not x or x["state"] != "OPEN":
            continue
        if x["assignees"]["totalCount"] > 0 or x["comments"]["totalCount"] > f["max_comments"]:
            continue
        if (x.get("author") or {}).get("__typename") == "Bot" or BOT.search((x.get("author") or {}).get("login") or ""):
            continue
        pr = linked_pr(x)
        if pr:
            continue
        body = x.get("body") or ""
        created = dt.datetime.fromisoformat(x["createdAt"].replace("Z", "+00:00"))
        c.update(dict(
            comments=x["comments"]["totalCount"], labels=[n["name"] for n in x["labels"]["nodes"]],
            age_hours=round((now - created).total_seconds() / 3600, 1), body_len=len(body),
            has_repro="```" in body, author=(x.get("author") or {}).get("login"),
            author_assoc=x["authorAssociation"], strict=c["repo_name"] in strict))
        leads.append(c)
    funnel["no_assignee_no_pr_quiet"] = len(leads)
    # enrichment for the top by pre-score
    for l in leads:
        l["score"] = score(l, f, known)
    leads.sort(key=lambda l: l["score"], reverse=True)
    for l in leads[: a.top]:
        sh, n = outside_share(l["repo_name"])
        l["outside_share"], l["outside_authors"] = sh, n
        low = l["stars"] < f.get("low_floor_stars", 2000)
        if sh is None or (n or 0) < 3 or sh < 0.15 or (l["stars"] < f["min_stars"] and sh < f["exception_min_outside_merge_share"])                 or (low and sh < f.get("low_floor_min_outside_share", 0.5)):
            l["drop"] = True
            continue
        l["score"] = score(l, f, known)
    leads = [l for l in leads if not l.get("drop") and l.get("outside_share") is not None]
    leads.sort(key=lambda l: l["score"], reverse=True)
    per, capped = {}, []
    for l in leads:
        per[l["repo_name"]] = per.get(l["repo_name"], 0) + 1
        if per[l["repo_name"]] <= 2:
            capped.append(l)
    leads = capped
    funnel["final"] = len(leads)
    feed = {
        "schema": 1, "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "params_version": prof.get("generated_on"),
        "window_hours": hours, "dataset_latest": ch("SELECT max(created_at) AS t FROM github_events WHERE event_type='IssuesEvent'")[0]["t"],
        "funnel": funnel,
        "leads": [{k: l[k] for k in ("repo_name", "number", "title", "labels", "comments", "age_hours", "stars", "lang",
                                      "license", "author", "author_assoc", "lane_hint", "has_repro", "body_len", "strict",
                                      "outside_share", "outside_authors", "score", "score_parts", "topics") if k in l} for l in leads[:60]],
    }
    print(json.dumps(funnel), file=sys.stderr)
    if a.dry:
        for i, l in enumerate(feed["leads"][:40], 1):
            neg = ",".join(k for k, v in l["score_parts"].items() if v < 0)
            print(f"{i:2} {l['score']:5} {l['stars']:>7} {l['age_hours']:>5}h c{l['comments']} {l['repo_name']}#{l['number']} {l['title'][:50]} [{neg}]")
        return
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "latest.json").write_text(json.dumps(feed, indent=1))
    md = [f"# Fresh leads, generated {feed['generated_at']}", "",
          f"Dataset latest event {feed['dataset_latest']}, window {hours} h. Funnel: {funnel}", "",
          "| score | repo | issue | age h | stars | comments | why |", "|---|---|---|---|---|---|---|"]
    for l in feed["leads"][:30]:
        why = ", ".join(f"{k} {v}" for k, v in l["score_parts"].items() if v)
        t = l["title"].replace("|", "/")[:70]
        md.append(f"| {l['score']} | {l['repo_name']} | [#{l['number']}](https://github.com/{l['repo_name']}/issues/{l['number']}) {t} | "
                  f"{l['age_hours']} | {l['stars']} | {l['comments']} | {why} |")
    (out / "latest.md").write_text("\n".join(md) + "\n")
    log("wrote", out)


if __name__ == "__main__":
    main()
