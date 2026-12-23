"""The list for the website. docs/app.js opens it with the password; the format of the lock is in vault.py."""
import collections, json
from . import letter, sources
from .mail import line
from .match import Match
from .state import age, stamp

NAME, MORE, BLOCK = "list.page", "more.page", 65536                                 # filled up to whole blocks: the size of the public file does not tell the number of jobs
FIT = {"strong": 0, None: 1, "possible": 1, "weak": 2}
ORDER = {"good fit": 0, "gap": 1, "unsure": 2}


def empty():
    return json.dumps({"jobs": [], "kit": "", "held": "", "dropped": [], "boards": [], "ai": False})


def rank(rec):
    return FIT.get((rec.get("ai") or {}).get("fit"), 1), -rec["match"], rec["id"]


def shown(run):
    """-> [(key, record)], best first, one entry per job, also when it is open in several cities or languages"""
    if not run.p:
        return []
    from .run import plain                                       # run.py loads this file first
    copy, firms = lambda k: k[:2] in sources.INDEXES, {}
    for k in sorted(run.jobs, key=lambda k: (copy(k), k)):
        firms.setdefault(plain(run.jobs[k]["c"]), run.jobs[k]["c"])                                        # "Acorn SE" in such a list is "Acorn" on ours
    own = [r for k, r in run.jobs.items() if not copy(k)]
    known = {run.group(r) for r in own}
    market = [r for r in own if r["first"][:10] < stamp()[:10]] or own                                     # the points stay the same all day, and copies do not move them
    m, groups, match, best = run.cfg["mail"], collections.defaultdict(list), Match(run.p, market), {}
    for k, r in run.jobs.items():
        if copy(k):
            r = {**r, "c": firms[plain(r["c"])]}
            if run.group(r) in known or k[:2] == "an" and age(r["first"]) > 24 * 14:
                continue                                         # the company's own board knows better, also when the job is closed
        if r.get("v") in ORDER and not r.get("out") and not r.get("gone") and f"{r['s']}/{r['b']}" in run.list and age(r["first"]) <= 24 * run.cfg["page"]["days"]:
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


def entry(run, k, rec):
    gaps, good = letter.notes({**rec, "d": "", "also": None}, run.applied_to(rec))
    ai, link, has, miss = rec.get("ai"), letter.link(rec), rec.get("has") or [], rec.get("miss") or []
    like, role, firm = rec["near"]
    return {"key": run.st.vault.code("page " + run.group(rec))[:16], "text": run.st.text_name(k), "file": f"jobs_{letter.slug(rec)}.txt",
            "title": line(rec["t"], 120), "company": line(rec["c"], 60), "city": line(letter.city(rec), 60), "where": rec["w"], "date": rec["d"], "first": rec["first"],
            "verdict": rec["v"], "score": rec["match"], "skills": rec.get("own") or [],
            "known": [len(has), len(has) + len(miss)], "missing": sorted(miss, key=lambda s: (-run.p["df"][s], s))[:6], "like": line(f"{role}, {firm}", 130) if like >= 0.5 else "",
            "applied": rec["applied"], "more": [[line(name, 60), url] for name, url in rec["more"] if url.startswith("https://")][:8], "risen": rec["risen"], "open": rec["risen"] <= (run.run.get("first_done") or ""), "gaps": gaps, "notes": good, "command": letter.command(rec),
            "second": second(rec) if second(rec) != link else "",
            "url": link if link.startswith("https://") else "", "ai": {"fit": ai["fit"], "summary": line(ai["summary"], 300), "gaps": [line(w, 80) for w, _ in ai["gaps"]]} if ai else None}


def text(run, dropped, boards, rows):
    return json.dumps({"jobs": [entry(run, k, r) for k, r in rows if k[:2] not in sources.INDEXES], "kit": (run.status.get("since") or "")[:10], "held": run.status.get("held") or "",
                       "dropped": dropped, "boards": boards, "ai": bool(run.client),
                       "ai_silent": bool(run.client and run.status.get("ai_bad") and age(run.status["ai_bad"]) > 3)}, ensure_ascii=False, sort_keys=True)


def more(run, rows):
    """The jobs from lists of many companies, in a file of their own: they change once an hour, the others in every search"""
    return json.dumps({"jobs": [entry(run, k, r) for k, r in rows if k[:2] in sources.INDEXES]}, ensure_ascii=False, sort_keys=True)
