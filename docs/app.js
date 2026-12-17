(() => {
  "use strict";
  const RAW = "https://raw.githubusercontent.com/A-RYAN-1/oss-radar/feed/";
  const $ = (s, r = document) => r.querySelector(s);
  const TYPES = [["bug", "Bug"], ["feature", "Feature"], ["docs", "Docs"], ["chore", "Chore"]];
  const TCOL = { bug: "--bug", feature: "--feature", docs: "--docs", chore: "--chore", other: "--other" };
  const LANES = ["WANTED", "CONFIRMED-BUG", "FEATURE", "AGED", "OPEN"];
  const LANGC = { JavaScript: "#f1e05a", TypeScript: "#3178c6", Python: "#3572a5", Go: "#00add8", Rust: "#dea584", "C++": "#f34b7d",
    C: "#8a8a8a", Java: "#b07219", Ruby: "#cc342d", Dart: "#00b4ab", Kotlin: "#a97bff", Swift: "#f05138", "C#": "#178600", PHP: "#4f5d95",
    Shell: "#89e051", HTML: "#e34c26", Zig: "#ec915c", Lua: "#000080", Vue: "#41b883" };
  const S = { tab: "backlog", q: "", type: "", lane: "", gate: "", lang: "", sort: "stars", per: false, uq: "", ulang: "", ugate: "", shown: 40, ushown: 60 };
  let issues = [], uni = [], gates = new Map(), uniMap = new Map(), meta = {};

  const h = (tag, attrs = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === "class") e.className = v; else if (k === "style") e.setAttribute("style", v);
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v === true ? "" : v);
    }
    for (const c of kids.flat()) if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(c));
    return e;
  };
  const svg = (d, w = 14) => { const n = document.createElementNS("http://www.w3.org/2000/svg", "svg"); n.setAttribute("viewBox", "0 0 24 24"); n.setAttribute("width", w); n.setAttribute("height", w);
    n.setAttribute("fill", "none"); n.setAttribute("stroke", "currentColor"); n.setAttribute("stroke-width", "1.8"); n.setAttribute("stroke-linecap", "round"); n.setAttribute("stroke-linejoin", "round");
    const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", d); n.append(p); return n; };
  const star = () => { const n = document.createElementNS("http://www.w3.org/2000/svg", "svg"); n.setAttribute("viewBox", "0 0 24 24");
    const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", "m12 2.8 2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 materialize".replace("materialize", "17.6l-5.9 3.2 1.2-6.5L2.5 9.7l6.6-.9z")); n.append(p); return n; };
  const fmt = n => n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e4 ? Math.round(n / 1e3) + "k" : n >= 1e3 ? (n / 1e3).toFixed(1) + "k" : String(n);
  const ago = iso => { const d = (Date.now() - new Date(iso)) / 36e5; return d < 1 ? "just now" : d < 24 ? Math.round(d) + " h ago" : Math.round(d / 24) + " d ago"; };
  const age = d => d < 1 ? "today" : d < 60 ? d + " d" : d < 700 ? Math.round(d / 30) + " mo" : (d / 365).toFixed(1) + " y";
  const safe = u => /^https:\/\/github\.com\//.test(u) ? u : "#";
  const tsv = t => t.split("\n").slice(1).filter(Boolean).map(l => l.split("\t"));
  const avatar = repo => h("img", { class: "avatar", loading: "lazy", width: 44, height: 44, alt: "", src: `https://github.com/${repo.split("/")[0]}.png?size=96`, onclick: () => openRepo(repo) });

  function gateOf(repo) {
    const g = gates.get(repo.toLowerCase());
    if (!g) return { v: "", text: "Rules not computed yet", rules: [], c: "--other" };
    const v = g[10], why = g[11] || "";
    return { v, text: v === "ACCEPT" ? "No special rules" : v === "BLOCKED" ? why : why, rules: why ? why.split("; ") : [], c: v === "BLOCKED" ? "--block" : v === "ACCEPT" ? "--ok" : "--rule", g };
  }
  const gateKey = repo => { const v = gateOf(repo).v; return v === "ACCEPT" ? "clear" : v === "ACCEPT WITH RULE" ? "rules" : v === "BLOCKED" ? "blocked" : "unknown"; };

  /* state in the URL hash, so a filtered view can be shared */
  const saveHash = () => { const p = new URLSearchParams(); for (const k of ["tab", "q", "type", "lane", "gate", "lang", "sort", "uq", "ulang", "ugate"]) if (S[k] && !(k === "tab" && S[k] === "backlog") && !(k === "sort" && S[k] === "stars")) p.set(k, S[k]); if (S.per) p.set("per", "1");
    history.replaceState(null, "", p.toString() ? "#" + p : location.pathname + location.search); };
  const loadHash = () => { const p = new URLSearchParams(location.hash.slice(1)); for (const k of ["tab", "q", "type", "lane", "gate", "lang", "sort", "uq", "ulang", "ugate"]) if (p.get(k)) S[k] = p.get(k); S.per = p.get("per") === "1"; S.repo = p.get("repo") || ""; };

  function filtered() {
    const q = S.q.trim().toLowerCase();
    let a = issues.filter(i => (!S.type || i.type === S.type) && (!S.lane || i.lane === S.lane) && (!S.lang || i.language === S.lang) &&
      (!S.gate || gateKey(i.repo) === S.gate) && (!q || (i.title + " " + i.repo + " " + i.labels.join(" ")).toLowerCase().includes(q)));
    const cmp = { stars: (x, y) => y.stars - x.stars || y.score - x.score, score: (x, y) => y.score - x.score || y.stars - x.stars,
      newest: (x, y) => x.age_days - y.age_days || y.stars - x.stars, discussed: (x, y) => (y.reactions * 2 + y.comments) - (x.reactions * 2 + x.comments) || y.stars - x.stars };
    a.sort(cmp[S.sort] || cmp.stars);
    if (S.per) { const seen = new Set(); a = a.filter(i => !seen.has(i.repo) && seen.add(i.repo)); }
    return a;
  }

  function card(i, n) {
    const g = gateOf(i.repo), [owner, name] = i.repo.split("/");
    return h("article", { class: "card", style: `animation-delay:${Math.min(n, 12) * 28}ms` },
      h("div", { class: "stars" }, avatar(i.repo), h("div", { class: "sc" }, star(), fmt(i.stars))),
      h("div", { class: "meta" }, h("button", { class: "repo", onclick: () => openRepo(i.repo) }, owner + " / ", h("b", {}, name)), h("span", { class: "num" }, "#" + i.number)),
      h("h3", { class: "title" }, h("a", { href: safe(i.url), target: "_blank", rel: "noopener" }, i.title)),
      h("div", { class: "row2" },
        h("span", { class: "tag", style: `--c:var(${TCOL[i.type] || "--other"})` }, i.type),
        h("span", { class: "tag lane" }, i.lane.replace("-", " ").toLowerCase()),
        i.language && h("span", { class: "tag soft" }, i.language),
        h("span", { class: "sig", title: "Age of the issue" }, svg("M12 7v5l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z"), age(i.age_days)),
        i.comments > 0 && h("span", { class: "sig", title: "Comments" }, svg("M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"), i.comments),
        i.reactions > 0 && h("span", { class: "sig", title: "Reactions" }, svg("M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"), i.reactions),
        h("button", { class: "gate", style: `--c:var(${g.c})`, title: g.rules.join(" · ") || g.text, onclick: () => openRepo(i.repo) }, h("i"), h("span", {}, g.v === "ACCEPT" ? "Clear to take" : g.v === "BLOCKED" ? "Blocked: " + g.text : g.v ? g.rules[0] + (g.rules.length > 1 ? ` +${g.rules.length - 1}` : "") : "Rules pending"))));
  }

  function renderBacklog() {
    const a = filtered(), box = $("#list");
    box.replaceChildren();
    $("#count").textContent = `${a.length.toLocaleString()} free issue${a.length === 1 ? "" : "s"}${S.per ? " (one per repository)" : ""}`;
    if (!a.length) box.append(h("div", { class: "state" }, h("b", {}, "Nothing matches"), "Loosen a filter or clear the search.", h("br"), h("button", { onclick: reset }, "Clear filters")));
    a.slice(0, S.shown).forEach((i, n) => box.append(card(i, n)));
    $("#more").hidden = a.length <= S.shown;
    $("#more").textContent = `Show more (${Math.min(40, a.length - S.shown)} of ${a.length - S.shown} left)`;
    saveHash();
  }

  function renderUniverse() {
    const q = S.uq.trim().toLowerCase(), free = new Map();
    for (const i of issues) free.set(i.repo, (free.get(i.repo) || 0) + 1);
    const a = uni.filter(u => (!S.ulang || u.language === S.ulang) && (!S.ugate || gateKey(u.repo) === S.ugate) && (!q || u.repo.toLowerCase().includes(q) || u.topics.includes(q)));
    const box = $("#ulist"), top = uni[0] ? uni[0].stars : 1;
    box.replaceChildren();
    $("#ucount").textContent = `${a.length.toLocaleString()} repositories, descending by stars`;
    a.slice(0, S.ushown).forEach((u, n) => {
      const g = gateOf(u.repo), [o, nm] = u.repo.split("/");
      box.append(h("div", { class: "urow", tabindex: 0, role: "button", style: `animation-delay:${Math.min(n, 12) * 20}ms`, onclick: () => openRepo(u.repo), onkeydown: e => { if (e.key === "Enter") openRepo(u.repo); } },
        h("img", { class: "avatar", loading: "lazy", width: 40, height: 40, alt: "", style: "width:40px;height:40px;cursor:pointer", src: `https://github.com/${o}.png?size=80` }),
        h("div", { class: "rn" }, nm, h("small", {}, o)),
        h("div", { class: "bw" }, h("div", { class: "sc", style: "justify-content:flex-start" }, star(), fmt(u.stars)), h("div", { class: "bar" }, h("i", { style: `width:${Math.max(3, u.stars / top * 100)}%` }))),
        h("div", {}, u.language ? h("span", { class: "lang", style: `--lc:${LANGC[u.language] || "var(--other)"}` }, h("i"), u.language) : null,
          h("div", { class: "why" }, g.v === "ACCEPT" ? "No special rules" : g.rules.join(" · ") || "Rules pending")),
        h("span", { class: "free" }, free.get(u.repo) ? `${free.get(u.repo)} free` : "")));
    });
    $("#umore").hidden = a.length <= S.ushown;
    saveHash();
  }

  function openRepo(repo) {
    const u = uniMap.get(repo.toLowerCase()), g = gateOf(repo), gt = g.g, [o, n] = repo.split("/");
    const list = issues.filter(i => i.repo === repo).sort((x, y) => y.score - x.score).slice(0, 8);
    const body = $("#sheet-body"); body.replaceChildren(...[
      h("div", { class: "dh" }, h("img", { class: "avatar", width: 56, height: 56, alt: "", src: `https://github.com/${o}.png?size=112` }),
        h("div", {}, h("h2", {}, repo), h("p", {}, u ? `${u.language || "Mixed"} · ${u.license}` : ""))),
      h("div", { class: "kv" },
        h("div", {}, h("span", {}, "Stars"), h("b", {}, u ? u.stars.toLocaleString() : "-")),
        h("div", {}, h("span", {}, "Open issues"), h("b", {}, u ? u.open.toLocaleString() : "-")),
        h("div", {}, h("span", {}, "AI policy"), h("b", {}, gt ? ({ ok: "Allowed", disclose: "Disclose use", "human-text": "Human-written text", banned: "Banned" }[gt[1]] || gt[1]) : "-")),
        h("div", {}, h("span", {}, "Build"), h("b", {}, gt ? (gt[7] === "cloud" ? "Heavy: use CI" : "Light") : "-")),
        h("div", {}, h("span", {}, "Outside PRs merged"), h("b", {}, gt && gt[4] ? Math.round(gt[4] * 100) + " %" : "-")),
        h("div", {}, h("span", {}, "Median days to merge"), h("b", {}, gt && gt[5] ? gt[5] : "-"))),
      h("h3", {}, "Contribution rules"),
      h("div", { class: "rules" }, g.rules.length ? g.rules.map(r => h("span", { class: "tag", style: `--c:var(${g.c})` }, r)) : h("span", { class: "tag", style: "--c:var(--ok)" }, gt ? "No special rules" : "Rules not computed yet")),
      h("p", { class: "num", style: "margin-top:10px" }, "Rules are followed politely; none is a reason to skip a repository. Merge share and merge time are information only."),
      list.length ? h("h3", {}, `Free issues (${issues.filter(i => i.repo === repo).length})`) : null,
      ...list.map(i => h("a", { class: "mini", href: safe(i.url), target: "_blank", rel: "noopener" }, h("b", {}, i.title),
        h("div", { class: "row2" }, h("span", { class: "tag", style: `--c:var(${TCOL[i.type] || "--other"})` }, i.type), h("span", { class: "tag lane" }, i.lane.replace("-", " ").toLowerCase()), h("span", { class: "sig" }, "#" + i.number + " · " + age(i.age_days))))),
      h("a", { class: "btn", href: safe(`https://github.com/${repo}`), target: "_blank", rel: "noopener" }, "Open on GitHub")].flat().filter(Boolean));
    const d = $("#drawer"); d.hidden = false; document.body.style.overflow = "hidden"; $(".sheet", d).focus();
  }
  const closeRepo = () => { $("#drawer").hidden = true; document.body.style.overflow = ""; };

  function reset() { Object.assign(S, { q: "", type: "", lane: "", gate: "", lang: "", sort: "stars", per: false, shown: 40 }); syncControls(); renderBacklog(); }

  function opt(sel, items, val) { sel.replaceChildren(...items.map(([v, t]) => h("option", { value: v, selected: v === val }, t))); }
  function syncControls() {
    $("#q").value = S.q; $("#per").checked = S.per; $("#uq").value = S.uq;
    const langs = [...new Set(issues.map(i => i.language).filter(Boolean))].sort(), ulangs = [...new Set(uni.map(u => u.language).filter(Boolean))].sort();
    opt($("#lane"), [["", "All lanes"], ...LANES.map(l => [l, l.replace("-", " ").toLowerCase()])], S.lane);
    opt($("#gate"), [["", "Any rules"], ["clear", "Clear to take"], ["rules", "Has rules to follow"], ["blocked", "Blocked by policy"]], S.gate);
    opt($("#lang"), [["", "All languages"], ...langs.map(l => [l, l])], S.lang);
    opt($("#sort"), [["stars", "Stars"], ["score", "Best score"], ["newest", "Newest"], ["discussed", "Most discussed"]], S.sort);
    opt($("#ulang"), [["", "All languages"], ...ulangs.map(l => [l, l])], S.ulang);
    opt($("#ugate"), [["", "Any rules"], ["clear", "Clear to take"], ["rules", "Has rules to follow"], ["blocked", "Blocked by policy"]], S.ugate);
    const cnt = t => issues.filter(i => i.type === t).length;
    $("#types").replaceChildren(h("button", { class: "chip", "aria-pressed": S.type === "", onclick: () => { S.type = ""; S.shown = 40; syncControls(); renderBacklog(); } }, "All", h("em", {}, issues.length)),
      ...TYPES.map(([k, t]) => h("button", { class: "chip", style: `--c:var(${TCOL[k]})`, "aria-pressed": S.type === k, onclick: () => { S.type = S.type === k ? "" : k; S.shown = 40; syncControls(); renderBacklog(); } }, h("i"), t, h("em", {}, cnt(k)))));
  }

  function stats() {
    const lang = new Set(uni.map(u => u.language).filter(Boolean)).size;
    $("#stats").replaceChildren(...[[uni.length.toLocaleString(), "repositories"], [issues.length.toLocaleString(), "free issues"], [meta.coverage || "-", "scanned this cycle"], [lang, "languages"], [meta.at ? ago(meta.at) : "-", "backlog updated"]]
      .map(([b, s]) => h("div", { class: "stat" }, h("b", {}, b), h("span", {}, s))));
  }

  function tab(t) {
    S.tab = t;
    for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-selected", b.dataset.tab === t);
    $("#view-backlog").hidden = t !== "backlog"; $("#view-universe").hidden = t !== "universe";
    t === "backlog" ? renderBacklog() : renderUniverse(); window.scrollTo({ top: 0 });
  }

  function skeleton() { $("#list").replaceChildren(...Array.from({ length: 6 }, () => h("div", { class: "sk" }))); }
  function failed(e) { $("#list").replaceChildren(h("div", { class: "state" }, h("b", {}, "The feed did not load"), String(e.message || e), h("br"), h("button", { onclick: load }, "Try again"))); }

  async function load() {
    skeleton();
    try {
      const get = async (f, json) => { const r = await fetch(RAW + f, { cache: "no-cache" }); if (!r.ok) throw new Error(f + " " + r.status); return json ? r.json() : r.text(); };
      const [bl, ut, gt] = await Promise.all([get("backlog.json", true), get("universe.tsv"), get("gates.tsv").catch(() => "")]);
      meta = { at: bl.at, coverage: bl.coverage };
      uni = tsv(ut).filter(r => r[7] === "code").map(r => ({ repo: r[0], stars: +r[1], language: r[2], issues: r[3], open: +r[4], license: r[5], topics: (r[9] || "").toLowerCase() }));
      uniMap = new Map(uni.map(u => [u.repo.toLowerCase(), u]));
      gates = new Map(tsv(gt).map(r => [r[0].toLowerCase(), r]));
      issues = (bl.all || []).map(i => ({ ...i, language: (uniMap.get(i.repo.toLowerCase()) || {}).language || "" }));
      syncControls(); stats(); tab(S.tab); if (S.repo) openRepo(S.repo);
    } catch (e) { failed(e); }
  }

  /* wiring */
  const debounce = (f, ms = 120) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; };
  $("#q").addEventListener("input", debounce(e => { S.q = e.target.value; S.shown = 40; renderBacklog(); }));
  $("#uq").addEventListener("input", debounce(e => { S.uq = e.target.value; S.ushown = 60; renderUniverse(); }));
  for (const [id, k] of [["lane", "lane"], ["gate", "gate"], ["lang", "lang"], ["sort", "sort"]]) $("#" + id).addEventListener("change", e => { S[k] = e.target.value; S.shown = 40; renderBacklog(); });
  for (const [id, k] of [["ulang", "ulang"], ["ugate", "ugate"]]) $("#" + id).addEventListener("change", e => { S[k] = e.target.value; S.ushown = 60; renderUniverse(); });
  $("#per").addEventListener("change", e => { S.per = e.target.checked; S.shown = 40; renderBacklog(); });
  $("#more").addEventListener("click", () => { S.shown += 40; renderBacklog(); });
  $("#umore").addEventListener("click", () => { S.ushown += 60; renderUniverse(); });
  for (const b of document.querySelectorAll(".tabs button")) b.addEventListener("click", () => tab(b.dataset.tab));
  for (const x of document.querySelectorAll("[data-close]")) x.addEventListener("click", closeRepo);
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") closeRepo();
    if (e.key === "/" && !/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) { e.preventDefault(); $(S.tab === "backlog" ? "#q" : "#uq").focus(); }
  });
  $("#theme").addEventListener("click", () => { const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark"; document.documentElement.dataset.theme = t; localStorage.setItem("radar-theme", t); });
  document.documentElement.dataset.theme = localStorage.getItem("radar-theme") || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
  loadHash(); load();
})();
