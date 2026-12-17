#!/usr/bin/env python3
"""Repo gate table: one row per universe repo, computed once a week from public data.

Per repo, one batched GraphQL read of: the policy files (AGENTS.md, AI policies, CONTRIBUTING, the
approved-contributors list, the PR template) and the last 30 merged and 30 closed PRs. Output:
gates.tsv with the AI policy class, assignment-first, CLA or DCO, outside-PR merge share and median
days to merge, build weight, platform, and a verdict ACCEPT, ACCEPT WITH RULE or BLOCKED with the
reason. Our own open-PR counts are not here: the consumer applies its cap. Public data only.

  gates.py --feed DIR [--limit N] [--user A-RYAN-1]
"""
import argparse, datetime as dt, json, re, statistics, subprocess, sys, time
from pathlib import Path

T0 = time.time()
FILES = ["AGENTS.md", "CLAUDE.md", "AI_POLICY.md", "LLM_POLICY.md", ".github/AI_POLICY.md", "docs/AI_POLICY.md",
         "CONTRIBUTING.md", ".github/CONTRIBUTING.md", "docs/CONTRIBUTING.md", ".github/APPROVED_CONTRIBUTORS",
         ".github/pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE.md"]
BAN = re.compile(r"(do not|don't|will not|won't|never) (accept|allow|review|merge)[^.\n]{0,40}(AI|LLM)[- ]?(generated|assisted|written)|"
                 r"(AI|LLM)[- ]?(generated|assisted|written) (contributions|prs?|pull requests|patches|submissions)[^.\n]{0,30}(are|will be|is) (closed|rejected|banned|not accepted|not allowed)|"
                 r"no (AI|LLM)[- ]?(generated|assisted) (code|contributions|prs?)", re.I)
HUMAN = re.compile(r"human[- ]written|(their|your|the contributor'?s) own (words|reasoning)|written by (a )?human|"
                   r"must (be )?(written|come) (by|from) (a )?human|human[- ]only|no LLM[- ]generated (text|comments|descriptions)", re.I)
DISCLOSE = re.compile(r"disclos\w+[^.\n]{0,60}(AI|LLM|tool)|(AI|LLM)[- ](assisted|generated)[^.\n]{0,80}(disclos|mention|state|indicate|label)|"
                      r"co-authored-by[^.\n]{0,30}(AI|LLM|claude|copilot)|assisted-by", re.I)
ASSIGN = re.compile(r"/assign|wait (to be|for) assign|be assigned (before|to the issue)|comment (on the issue )?(before|first)|"
                    r"claim (the|an) issue|ask (to be )?assign|do not (open|submit|send) a (pr|pull request) (without|before)|"
                    r"issue (must|should) be assigned|open an issue first|discuss(ed)? (it )?(in an issue )?first", re.I)
QUALITY = re.compile(r"(generic|low[- ]quality|unreviewed|unverified|lazy|sloppy|careless|unchecked) (AI|LLM)[- ]?(generated|written)?", re.I)
CLA = re.compile(r"\bCLA\b|contributor license agreement|\bDCO\b|signed-off-by|sign[- ]?off", re.I)
OUTSIDE = {"CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR", "FIRST_TIMER", "NONE"}
PLATFORM_LANG = {"C#": "windows", "Swift": "macos/ios", "Objective-C": "macos/ios", "Objective-C++": "macos/ios",
                 "Kotlin": "android", "Dart": "flutter"}
PLATFORM_TOPIC = {"windows": "windows", "macos": "macos", "ios": "ios", "android": "android", "wpf": "windows",
                  "winui": "windows", "uwp": "windows", "swiftui": "macos/ios", "appkit": "macos"}


def log(*a):
    print(f"[{time.time() - T0:5.1f}s]", *a, file=sys.stderr, flush=True)


def gql(query, timeout=120):
    p = subprocess.run(["gh", "api", "graphql", "-f", "query=" + query], capture_output=True, text=True, timeout=timeout)
    out = p.stdout.strip()
    if not out:
        raise RuntimeError("graphql: " + p.stderr.strip()[:300])
    d = json.loads(out)
    if d.get("data") is None:
        raise RuntimeError("graphql: " + json.dumps(d)[:300])
    return d["data"]


def prs(alias, state, date):
    return (f'{alias}: pullRequests(first:30, states:{state}, orderBy:{{field:UPDATED_AT, direction:DESC}}) {{ nodes {{ '
            f'authorAssociation createdAt {date} }} }}')


def build_query(repos):
    parts = []
    for j, r in enumerate(repos):
        o, n = r.split("/", 1)
        objs = " ".join(f'f{i}: object(expression:"HEAD:{p}") {{ ... on Blob {{ text }} }}' for i, p in enumerate(FILES))
        parts.append(f'r{j}: repository(owner:{json.dumps(o)}, name:{json.dumps(n)}) {{ diskUsage '
                     f'repositoryTopics(first:15) {{ nodes {{ topic {{ name }} }} }} {objs} '
                     f'{prs("m", "MERGED", "mergedAt")} {prs("c", "CLOSED", "closedAt")} }}')
    return "query{" + " ".join(parts) + "}"


def days(a, b):
    f = lambda s: dt.datetime.fromisoformat(s.rstrip("Z"))
    return (f(b) - f(a)).total_seconds() / 86400


def gate(repo, lang, x, user):
    texts = {FILES[i]: (x.get(f"f{i}") or {}).get("text") or "" for i in range(len(FILES))}
    policy = "\n".join(t for p, t in texts.items() if "AI_POLICY" in p or "LLM_POLICY" in p or p in ("AGENTS.md", "CLAUDE.md"))
    allt = "\n".join(texts.values())
    approved = texts[".github/APPROVED_CONTRIBUTORS"]
    allt = QUALITY.sub("", allt)
    if BAN.search(allt):
        ai = "banned"
    elif HUMAN.search(allt):
        ai = "human-text"
    elif DISCLOSE.search(allt):
        ai = "disclose"
    else:
        ai = "ok"
    approved_only = bool(approved.strip()) and user.lower() not in approved.lower()
    assign = bool(ASSIGN.search(allt))
    cla = bool(CLA.search(allt))
    merged = [p for p in x["m"]["nodes"] if p]
    closed = [p for p in x["c"]["nodes"] if p]
    om = [p for p in merged if p["authorAssociation"] in OUTSIDE]
    oc = [p for p in closed if p["authorAssociation"] in OUTSIDE]
    share = round(len(om) / (len(om) + len(oc)), 2) if len(om) + len(oc) >= 8 else ""
    med = round(statistics.median(days(p["createdAt"], p["mergedAt"]) for p in om), 1) if len(om) >= 3 else ""
    topics = {n["topic"]["name"] for n in x["repositoryTopics"]["nodes"] if n}
    plat = PLATFORM_LANG.get(lang, "") or next((v for k, v in PLATFORM_TOPIC.items() if k in topics), "")
    size_mb = round((x.get("diskUsage") or 0) / 1024)
    build = "cloud" if size_mb > 400 or lang in ("C++", "Rust", "C") and size_mb > 150 else "light"
    reasons, rules = [], []
    if ai == "banned":
        reasons.append("AI contributions banned")
    if approved_only:
        reasons.append("approved-contributors list without us")
    if share != "" and share < 0.15:
        reasons.append(f"outside PRs rarely merge ({share})")
    if med != "" and med > 45:
        reasons.append(f"slow to merge ({med} days)")
    if plat in ("windows", "macos", "macos/ios", "ios"):
        reasons.append(f"needs {plat}")
    if ai == "human-text":
        rules.append("human-written text")
    if ai == "disclose":
        rules.append("disclose AI use")
    if assign:
        rules.append("assignment first")
    if cla:
        rules.append("CLA or DCO")
    if build == "cloud":
        rules.append("cloud builds only")
    verdict = "BLOCKED" if reasons else ("ACCEPT WITH RULE" if rules else "ACCEPT")
    return [repo, ai, "yes" if assign else "no", "yes" if cla else "no", share, med, len(om), build, size_mb, plat,
            verdict, "; ".join(reasons or rules)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--feed", required=True)
    ap.add_argument("--limit", type=int, default=100000)
    ap.add_argument("--user", default="A-RYAN-1")
    ap.add_argument("--chunk", type=int, default=4)
    a = ap.parse_args()
    feed = Path(a.feed)
    rows = []
    for l in (feed / "universe.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        f = l.split("\t")
        if f[7] == "code":
            rows.append((f[0], f[2]))
    rows = rows[:a.limit]
    out = []
    for i in range(0, len(rows), a.chunk):
        part = rows[i:i + a.chunk]
        try:
            d = gql(build_query([r for r, _ in part]))
        except Exception as e:
            log("chunk failed", str(e)[:150])
            time.sleep(10)
            continue
        for j, (repo, lang) in enumerate(part):
            if d.get(f"r{j}"):
                out.append(gate(repo, lang, d[f"r{j}"], a.user))
        if (i // a.chunk) % 25 == 0:
            log(f"{len(out)}/{len(rows)} repos")
    if len(out) < len(rows) * 0.8:
        raise RuntimeError(f"only {len(out)} of {len(rows)} repos read, keeping the old file")
    head = "repo\tai_policy\tassignment_first\tcla_dco\toutside_merge_share\tmedian_days_to_merge\toutside_merged_30\tbuild\tsize_mb\tplatform\tverdict\twhy\n"
    (feed / "gates.tsv").write_text(head + "\n".join("\t".join(map(str, r)) for r in out) + "\n", encoding="utf-8")
    log(f"wrote {len(out)} rows")


if __name__ == "__main__":
    main()
