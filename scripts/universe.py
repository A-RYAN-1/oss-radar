#!/usr/bin/env python3
"""Universe producer: every active, OSI-licensed repo with MIN_STARS or more, descending by stars.

Public data only (GitHub search through the `gh` CLI, any token). The search returns at most 1000
rows per query, so the star range is split until each band fits. Writes universe.tsv; rows named in
universe-exclude.tsv (lists, tutorials, study repos) are marked, not dropped, so a human can veto.
A failed run leaves the old file alone.
"""
import argparse, datetime as dt, json, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OSI = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "GPL-2.0", "GPL-3.0", "LGPL-2.1", "LGPL-3.0",
       "AGPL-3.0", "MPL-2.0", "EPL-2.0", "Unlicense", "0BSD", "Zlib", "BSL-1.0", "Artistic-2.0", "OFL-1.1", "CC0-1.0"}
LISTY = re.compile(r"awesome|tutorial|handbook|guide|interview|roadmap|learning|computer-science|gitignore|public-apis|"
                   r"freecodecamp|skills?$|superpowers|activation|cheat|curated|-list$|^list|study|course|books?$|prompts?$", re.I)
LISTY_TOPIC = {"awesome", "awesome-list", "tutorial", "education", "interview", "interview-questions", "learning",
               "roadmap", "list", "books", "cheatsheet", "study", "course", "free-programming-books"}
LISTY_LANG = {"", "Markdown", "Batchfile"}
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:5.1f}s]", *a, file=sys.stderr, flush=True)


def search(q, page):
    for attempt in range(4):
        p = subprocess.run(["gh", "api", "-X", "GET", "search/repositories", "-f", f"q={q}", "-f", "sort=stars",
                            "-f", "order=desc", "-f", "per_page=100", "-f", f"page={page}"],
                           capture_output=True, text=True, timeout=60)
        if p.returncode == 0 and p.stdout.strip():
            return json.loads(p.stdout)
        time.sleep(20 * (attempt + 1))
    raise RuntimeError("search failed: " + p.stderr.strip()[:200])


def band(lo, hi, since, out):
    q = f"stars:{lo}..{hi} pushed:>={since} archived:false fork:false"
    first = search(q, 1)
    total = first["total_count"]
    if total > 1000 and hi > lo:
        mid = (lo + hi) // 2
        band(mid + 1, hi, since, out)
        band(lo, mid, since, out)
        return
    items, pages = first["items"], min(10, (total + 99) // 100)
    for pg in range(2, pages + 1):
        items += search(q, pg)["items"]
        time.sleep(2.2)
    out.extend(items)
    log(f"stars {lo}..{hi}: {total} repos")
    time.sleep(2.2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT))
    ap.add_argument("--min-stars", type=int, default=20000)
    ap.add_argument("--max-stars", type=int, default=2000000)
    ap.add_argument("--days", type=int, default=60)
    a = ap.parse_args()
    since = (dt.date.today() - dt.timedelta(days=a.days)).isoformat()
    ex = {}
    exf = ROOT / "universe-exclude.tsv"
    if exf.exists():
        for l in exf.read_text(encoding="utf-8").splitlines():
            if l.strip() and not l.startswith("#"):
                k, _, why = l.partition("\t")
                ex[k.strip().lower()] = why.strip() or "excluded"
    items = []
    band(a.min_stars, a.max_stars, since, items)
    seen, rows = set(), []
    for r in sorted(items, key=lambda r: -r["stargazers_count"]):
        n = r["full_name"]
        if n in seen:
            continue
        seen.add(n)
        spdx = (r.get("license") or {}).get("spdx_id") or ""
        if spdx not in OSI:
            continue
        why = ex.get(n.lower()) or ex.get(n.split("/")[1].lower(), "")
        if not why and (LISTY.search(n.split("/")[1]) or LISTY_TOPIC & set(r.get("topics") or [])
                        or (r.get("language") or "") in LISTY_LANG):
            why = "auto: list, tutorial or non-code"
        rows.append([n, r["stargazers_count"], r.get("language") or "", "yes" if r.get("has_issues") else "no",
                     r["open_issues_count"], spdx, r["pushed_at"][:10], "exclude" if why else "code", why,
                     ",".join((r.get("topics") or [])[:6])])
    if len(rows) < 50:
        raise RuntimeError(f"only {len(rows)} rows, keeping the old file")
    head = "repo\tstars\tlanguage\tissues\topen_issues\tlicense\tpushed\tclass\treason\ttopics\n"
    (Path(a.out) / "universe.tsv").write_text(head + "\n".join("\t".join(map(str, r)) for r in rows) + "\n", encoding="utf-8")
    log(f"wrote {len(rows)} rows, {sum(r[7]=='code' for r in rows)} code")


if __name__ == "__main__":
    main()
