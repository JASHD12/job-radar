"""How close is a job to what the owner of the kit applies to? 0 to 100. Everything comes from the kit: a new kit changes the order."""
import collections, functools, math, re
from . import core

NOISE = set("m w d f x i gn all genders gender human mensch div the a an of and or for in at to with on ii iii iv sr senior junior jr lead mid level staff associate".split())
LOSS = {"good fit": 0, "gap": 15, "unsure": 30}


@functools.lru_cache(None)
def title_words(title):
    """Words and pairs of words that tell the kind of work: no level, no gender, no city."""
    t = re.sub(r"\b(full|back|front)[\s-]?(stack|end)\b", r"\1\2", core.CITY_END.sub("", core.GENDER.sub(" ", title)).lower())
    w = [x for x in re.findall(r"[^\W\d_]+[+#]*", t) if x not in NOISE]
    return frozenset(w) | {f"{a} {b}" for a, b in zip(w, w[1:])}


class Match:
    def __init__(self, p, jobs):
        """jobs = all stored jobs, also those dropped by title: they tell which words and skills are common in the market."""
        jobs = list(jobs)
        judged = [r for r in jobs if r.get("v") and r.get("has") is not None]
        self.p, self.all, self.n = p, len(jobs), len(judged)
        self.titles = collections.Counter(w for r in jobs for w in title_words(r["t"]))
        self.skills = collections.Counter(s for r in judged for s in r["has"] + r["miss"])
        self.roles = [(self.vector(role), role, company) for company, role in p["applied"] if role and not core.STUDENT.search(role)]

    def vector(self, title):
        v = {w: math.log((self.all + 1) / (self.titles[w] + 0.5)) for w in title_words(title)}
        size = math.sqrt(sum(x * x for x in v.values())) or 1
        return {w: x / size for w, x in v.items()}

    def role(self, title):
        """-> mean likeness to the three nearest titles applied to, then likeness, title and company of the nearest one"""
        v = self.vector(title)
        near = sorted(((sum(x * u.get(w, 0) for w, x in v.items()), r, c) for u, r, c in self.roles), reverse=True)[:3]
        return (sum(x[0] for x in near) / len(near), *near[0]) if near else (0.3, 0, "", "")       # no applications known: the middle

    def work(self, skills):
        """Skills that stand more often in the saved ads of the kit than in the market count up, the others down."""
        if self.p["n"] < 30 or self.n < 100:
            return -0.6                                          # too little to compare: the middle
        lift = lambda s: math.log((self.p["df"][s] + 1) / (self.p["n"] + 2) * (self.n + 2) / (self.skills[s] + 1))
        return sum(max(-2, min(2, lift(s))) for s in skills) / math.sqrt(len(skills) + 4)

    def points(self, rec):
        """-> number, (likeness, title, company) of the nearest application"""
        part = lambda v, low, high: max(0, min(1, (v - low) / (high - low)))
        has, miss = rec.get("has") or [], rec.get("miss") or []
        mean, *near = self.role(rec["t"])
        cover = sum(self.p["proof"].get(s, 0) for s in has) / (len(has) + len(miss) + 2)
        n = 45 * part(mean, 0, 0.6) + 35 * part(self.work(has + miss), -2.2, 1) + 20 * part(cover, 0.4, 0.8) - LOSS[rec["v"]]
        return max(0, round(n)), near
