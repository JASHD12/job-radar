"""The list for the website. docs/app.js opens it with the password; the format of the lock is in vault.py."""
import collections, functools, json, pathlib
from . import core, letter, sources
from .mail import line
from .match import Match
from .state import age, stamp

NAME, MORE, FIRMS, FAR, BLOCK = "list.page", "more.page", "companies.page", {"AB": "abroad.page", "WW": "world.page"}, 65536                                 # filled up to whole blocks: the size of the public file does not tell the number of jobs
FIT = {"strong": 0, None: 1, "possible": 1, "weak": 2}
ORDER = {"good fit": 0, "gap": 1, "unsure": 2}
TITLE = {"title": "the title is no software, data or AI work", "student": "student job", "contract": "contract or part-time job", "other technology": "the title names a technology that is not in your kit",
         "spoken language": "the title asks for a language"}      # reasons of core.title_out()
READER = {"gh": "Greenhouse", "as": "Ashby", "lv": "Lever", "le": "Lever", "wd": "Workday", "or": "Oracle", "ef": "Eightfold", "pe": "Personio", "rc": "Recruitee", "wk": "Workable",
          "xf": "its own feed", "am": "its own site", "ap": "its own site", "an": "arbeitnow.com", "fh": "freehire.me", "sm": "its own site"}
BOARD = {"gh": "https://job-boards.greenhouse.io/{}", "as": "https://jobs.ashbyhq.com/{}", "lv": "https://jobs.lever.co/{}", "le": "https://jobs.eu.lever.co/{}",
         "pe": "https://{}.jobs.personio.de", "rc": "https://{}.recruitee.com", "wk": "https://apply.workable.com/{}"}


SPONSORS = pathlib.Path(__file__).parent.parent / "data/sponsors.txt"


@functools.lru_cache(None)
def sponsors():
    """{"UK": {company, ...}, "NL": {...}, "US": {...}, ...}"""
    from .run import plain
    out = collections.defaultdict(set)
    for x in open(SPONSORS, encoding="utf-8").read().split("\n") if SPONSORS.exists() else ():
        land, *names = x.partition("#")[0].split() or [""]
        out[land] |= {plain(n.replace("_", " ")) for n in names}
    return out


def empty():
    return json.dumps({"jobs": [], "kit": "", "held": "", "dropped": [], "boards": [], "ai": False})


def listed(run, rec):
    """Is its board still in data/companies.txt?"""
    return f"{rec['s']}/{rec['b']}" in run.list


def rank(rec):
    return FIT.get((rec.get("ai") or {}).get("fit"), 1), -rec["match"], rec["id"]


def shown(run, area=""):
    """-> [(key, record)], best first, either the normal list or the jobs of one place of core.FAR, one entry per job, also when it is open in several cities or languages"""
    if not run.p:
        return []
    from .run import plain                                       # run.py loads this file first
    copy, firms = lambda k: k[:2] in sources.INDEXES, {}
    for k in sorted(run.jobs, key=lambda k: (copy(k), k)):
        firms.setdefault(plain(run.jobs[k]["c"]), run.jobs[k]["c"])                                        # "Acorn SE" in such a list is "Acorn" on ours
    own = [r for k, r in run.jobs.items() if not copy(k)]
    known = {run.group(r) for r in own if r.get("gone") or listed(run, r)}                                 # a company that left the list knows only which jobs were closed
    near = [r for r in own if r["w"] not in core.FAR]
    market = [r for r in near if r["first"][:10] < stamp()[:10]] or near                                     # the points stay the same all day, and copies do not move them
    m, groups, match, best = run.cfg["mail"], collections.defaultdict(list), Match(run.p, market), {}
    for k, r in run.jobs.items():
        if (r["w"] if r["w"] in core.FAR else "") != area:
            continue
        if copy(k):
            r = {**r, "c": firms[plain(r["c"])]}
            if run.group(r) in known or k[:2] == "an" and age(r["first"]) > 24 * 14:
                continue                                         # the company's own board knows better, also when the job is closed
        if r.get("v") in ORDER and not r.get("out") and not r.get("gone") and listed(run, r) and age(r["first"]) <= 24 * run.cfg["page"]["days"]:
            if r["v"] == "good fit" or r["score"] >= m["daily_min_score"] or r["why"] == ["no text"]:
                n, near = match.points(r)
                best[k] = {**r, "match": n, "near": near}
                groups[run.group(r)].append(k)
    out = []
    for keys in groups.values():
        german = lambda k: bool(best[k].get("german"))
        done = {german(k) for k in keys if best[k].get("applied")}
        rest = [k for k in keys if not best[k].get("applied") and (not done or german(k) in done)]
        keys = rest or keys                                      # an application closes its own ad, also in the other language, but not another posting with the same title
        ai = next((best[k]["ai"] for k in keys if best[k].get("ai")), None)
        for k in keys:
            best[k]["ai"] = ai                                   # one answer counts for all cities
        keys.sort(key=lambda k: rank(best[k]) + (k,))
        rec = best[keys[0]]
        more = [(letter.city(best[k]) + (" (in German)" if german(k) else ""), letter.link(best[k])) for k in keys[1:]]
        out.append((keys[0], {**rec, "applied": not rest, "more": more, "risen": min(best[k].get("risen") or best[k]["first"] for k in keys)}))
    return sorted(out, key=lambda x: rank(x[1]) + (x[0],))


def second(rec):
    """Greenhouse shows every job itself too. Some companies link to an own site that is broken or slow."""
    if rec["s"] != "gh" or "greenhouse.io/" in (rec["u"] or ""):
        return ""
    return f"https://job-boards.greenhouse.io/embed/job_app?for={rec['b']}&token={rec['id']}"


ROLES = {"ds": r"\b(?:data|applied|decision) scien(?:ce|tist)", "ml": r"\bmachine learning\b|\bml\b|\bmlops\b|\bresearch engineer|\bdeep learning\b|\bcomputer vision\b",
         "ai": r"\bai\b|\bki\b|\bforward deployed\b|\bllm|\bgen ?ai\b|\bagent|\bnlp\b", "swe": ""}          # the first one that fits


def cv(p, rec):
    """Key of the kit's ready CV for this title. A key that is not known here counts when its whole role name stands in the title."""
    cvs, t = p.get("cvs", {}).get(letter.MARKET[rec["w"]], {}), f" {' '.join(core.words(core.GENDER.sub(' ', rec['t'])))} "
    other = next((k for k, name in cvs.items() if k not in ROLES and f" {' '.join(core.words(name))} " in t), None)
    return other or next((k for k, rule in ROLES.items() if k in cvs and core.re.search(rule, t)), None)


def last_sign(rec):
    """For jobs from lists of many companies: (day on which the job was last seen open, may it be closed by now?)"""
    if rec["s"] not in sources.INDEXES:
        return "", False
    day = max(rec.get("seen") or "", rec.get("checked") or "")
    return day, age((day or rec["first"][:10]) + "T23:59:59Z") > 24 * 7 if day or rec["s"] == "an" else False


def entry(run, k, rec):
    sign, old = last_sign(rec)
    gaps, good = letter.notes({**rec, "d": "", "also": None}, run.applied_to(rec))
    ai, link, has, miss = rec.get("ai"), letter.link(rec), rec.get("has") or [], rec.get("miss") or []
    like, role, firm = rec["near"]
    tools = set(run.p.get("tools", {}).values())                 # technologies first
    return {"key": run.st.vault.code("page " + run.group(rec))[:16], "text": run.st.text_name(k), "file": f"jobs_{letter.slug(rec)}.txt",
            "title": line(rec["t"], 120), "company": line(rec["c"], 60), "city": line(letter.near(rec), 60), "where": rec["w"], "date": rec["d"], "first": rec["first"],
            "verdict": rec["v"], "score": rec["match"], "skills": rec.get("own") or [],
            "known": [rec.get("said", len(has)), rec.get("said", len(has)) + len(miss)], "missing": sorted(miss, key=lambda s: (s not in tools, -run.p["df"][s], s))[:6],
            "cv": run.p.get("cvs", {}).get(letter.MARKET[rec["w"]], {}).get(cv(run.p, rec), ""), "visa": "ad" if rec.get("visa") == "help" else "list" if rec.get("sponsor") else "", "like": line(f"{role}, {firm}", 130) if like >= 0.5 else "",
            "applied": rec["applied"], "more": [[line(name, 60), url] for name, url in rec["more"] if url.startswith("https://")][:8], "risen": rec["risen"], "open": rec["risen"] <= (run.run.get("first_done") or ""), "gaps": gaps, "notes": good, "confirmed": sign, "old": old, "command": letter.command(rec),
            "second": second(rec) if second(rec) != link else "",
            "url": link if link.startswith("https://") else "", "ai": {"fit": ai["fit"], "summary": line(ai["summary"], 300), "gaps": [line(w, 80) for w, _ in ai["gaps"]]} if ai else None}


def few(rows):
    """Abroad there are thousands of jobs: the best 400, at most ten per company. Those with help for a visa are taken first."""
    from .run import plain
    count, out = collections.Counter(), []
    rows = [(k, {**r, "sponsor": sponsor(r)}) for k, r in rows]
    for k, r in sorted(rows, key=lambda x: not (x[1].get("visa") == "help" or x[1]["sponsor"])):           # the best come first in both groups
        count[plain(r["c"])] += 1
        if count[plain(r["c"])] <= 10:
            out.append((k, r))
    return sorted(out[:400], key=lambda x: rank(x[1]) + (x[0],))


def abroad(run, rows, every):
    """A file of its own. The website loads it only for the filter of these places."""
    return json.dumps({"jobs": [entry(run, k, r) for k, r in rows], "all": every}, ensure_ascii=False, sort_keys=True)


def sponsor(rec):
    """Countries of this job on whose public list of visa sponsors the company stands. Not on the list = nobody knows."""
    from .run import plain
    lands = set(core.world(rec["where"])) if rec["w"] == "WW" else {m.lastgroup for m in core.ABROAD.finditer(core.flat(rec["where"]))} - {None}
    return sorted(land for land in lands if plain(rec["c"]) in sponsors().get(land, ()))


def visa_sign(text, where, company):
    """Outside Europe and India a job counts only when the ad offers help with a visa or moving, or when the company sponsored visas there before."""
    said = core.visa(text, True)
    return said == "help" or not said and bool(sponsor({"w": "WW", "where": where, "c": company}))


def text(run, dropped, boards, rows):
    return json.dumps({"jobs": [entry(run, k, r) for k, r in rows if k[:2] not in sources.INDEXES], "kit": (run.status.get("since") or "")[:10], "held": run.status.get("held") or "",
                       "dropped": dropped, "boards": boards, "ai": bool(run.client),
                       "ai_silent": bool(run.client and run.status.get("ai_bad") and age(run.status["ai_bad"]) > 3)}, ensure_ascii=False, sort_keys=True)


def more(run, rows):
    """The jobs from lists of many companies, in a file of their own: they change once an hour, the others in every search"""
    return json.dumps({"jobs": [entry(run, k, r) for k, r in rows if k[:2] in sources.INDEXES]}, ensure_ascii=False, sort_keys=True)


def companies(run, rows, asked=()):
    """For the question "why is this job not on my page?": every company, how it is read, and why its open jobs are hidden.
    asked: companies that we ask for at freehire.me, also without any job."""
    from .run import plain
    firms, groups, on_page = {}, {}, {run.group(r) for _, r in rows}
    firm = lambda name: firms.setdefault(plain(name) or name, {"name": line(name, 60), "via": set(), "where": set(), "open": 0, "page": 0, "english": 0, "link": "", "trouble": "", "hidden": []})
    copy = lambda k: k[:2] in sources.INDEXES
    for n, b in run.list.items():
        if not copy(n):
            f, bad = firm(b.name or b.token), run.boards.get(n, {}).get("trouble")
            f["via"].add(READER[b.system])
            f["link"] = f["link"] or BOARD.get(b.system, "").format(b.token)
            f["trouble"] = f["trouble"] or bad and f"cannot be read since {bad[:10]}" or ""
    for name in asked:
        firm(name)["via"].add(READER["fh"])
    names = {}
    for k in sorted(run.jobs, key=lambda k: (copy(k), k)):       # the company's own board first, then copies, as in shown()
        r = run.jobs[k]
        name = names.setdefault(plain(r["c"]), r["c"])
        if not r.get("gone") and not listed(run, r):
            continue
        key = run.group({**r, "c": name} if copy(k) else r)
        if key not in groups:
            groups[key] = (k, name)
        elif not r.get("gone") and run.jobs[groups[key][0]].get("gone") and not copy(k):
            groups[key] = (k, name)                              # still open in another city
    for key, (k, name) in groups.items():
        r = run.jobs[k]
        if r.get("gone"):
            continue
        f, why = firm(name), r.get("why") or []
        f["via"].add(READER[r["s"]])
        f["where"].add(r["w"])
        f["open"] += 1
        f["english"] += bool(r.get("v")) and not {"German required", "ad in German"} & set(why)
        if key in on_page:
            f["page"] += 1
            continue
        reason = TITLE.get(r["out"], r["out"]) if r.get("out") else ", ".join(why) or ("found over 30 days ago" if r.get("v") in ORDER and age(r["first"]) > 24 * run.cfg["page"]["days"] else "only the best jobs abroad are shown" if r["w"] in core.FAR and (r.get("v") == "good fit" or r.get("v") in ORDER and r["score"] >= run.cfg["mail"]["daily_min_score"]) else "few of your skills")
        f["hidden"].append((r["w"] in core.FAR, not r.get("v") or bool(r.get("out")), -(r.get("score") or 0), line(r["t"], 100), line(letter.city(r), 50), letter.link(r), line(reason, 120)))
    out = [{**f, "via": sorted(f["via"]), "where": sorted(f["where"]), "hidden": [list(x[3:]) for x in sorted(f["hidden"])[:10]]} for f in firms.values()]
    return json.dumps({"companies": sorted(out, key=lambda f: f["name"].lower())}, ensure_ascii=False, sort_keys=True)
