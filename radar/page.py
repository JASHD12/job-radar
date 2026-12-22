"""The list for the website. docs/app.js opens it with the password; the format of the lock is in vault.py."""
import collections, json
from . import letter
from .mail import line
from .state import age

NAME, BLOCK = "list.page", 65536                                 # filled up to whole blocks: the size of the public file does not tell the number of jobs
FIT = {"strong": 0, None: 1, "possible": 1, "weak": 2}
ORDER = {"good fit": 0, "gap": 1, "unsure": 2}


def empty():
    return json.dumps({"jobs": [], "kit": "", "held": "", "dropped": [], "boards": [], "ai": False})


def rank(rec):
    return FIT.get((rec.get("ai") or {}).get("fit"), 1), ORDER[rec["v"]], -rec["score"], rec["id"]


def shown(run):
    """-> [(key, record)], best first, one entry per job, also when it is open in several cities"""
    m, groups = run.cfg["mail"], collections.defaultdict(list)
    for k, r in run.jobs.items():
        if r.get("v") in ORDER and not r.get("out") and not r.get("gone") and age(r["first"]) <= 24 * run.cfg["page"]["days"]:
            if r["v"] == "good fit" or r["score"] >= m["daily_min_score"] or r["why"] == ["no text"]:
                groups[run.group(r)].append(k)
    out = []
    for keys in groups.values():
        keys.sort(key=lambda k: rank(run.jobs[k]) + (k,))
        rec = run.jobs[keys[0]]
        cities = dict.fromkeys(letter.city(run.jobs[k]) for k in keys[1:])
        out.append((keys[0], {**rec, "also": [c for c in cities if c != letter.city(rec)]}))
    return sorted(out, key=lambda x: rank(x[1]) + (x[0],))


def entry(run, k, rec):
    gaps, good = letter.notes({**rec, "d": ""}, run.applied_to(rec))
    ai, link = rec.get("ai"), letter.link(rec)
    return {"key": run.st.vault.code("page " + run.group(rec))[:16], "text": run.st.text_name(k), "file": f"jobs_{letter.slug(rec)}.txt",
            "title": line(rec["t"], 120), "company": line(rec["c"], 60), "city": line(letter.city(rec), 60), "where": rec["w"], "date": rec["d"], "first": rec["first"],
            "verdict": rec["v"], "score": rec["score"], "skills": rec.get("own") or [], "gaps": gaps, "notes": good, "command": letter.command(rec),
            "url": link if link.startswith("https://") else "", "ai": {"fit": ai["fit"], "summary": line(ai["summary"], 300), "gaps": [line(w, 80) for w, _ in ai["gaps"]]} if ai else None}


def text(run, dropped, boards):
    return json.dumps({"jobs": [entry(run, k, r) for k, r in shown(run)], "kit": (run.status.get("since") or "")[:10], "held": run.status.get("held") or "",
                       "dropped": dropped, "boards": boards, "ai": bool(run.client)}, ensure_ascii=False, sort_keys=True)
