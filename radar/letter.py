"""The texts of the e-mails. Titles, companies and cities come from strangers: line() keeps them on one line."""
import re
from . import core
from .mail import line

PLACE = {"DE": "Germany", "IN": "India", "EU": "remote in Europe", "AB": "rest of Europe or the Emirates", "WW": "worldwide"}
MARKET = {"DE": "germany-fulltime", "IN": "india", "EU": "global", "AB": "global", "WW": "global"}
PLAIN = str.maketrans("äöüÄÖÜ", "aouAOU")                        # as core.GERMANY is written, same length


def slug(rec):
    name = re.sub(r"[^a-z0-9]+", "_", rec["c"].lower()).strip("_")[:30] or "company"
    return f"{name}_{re.sub(r'[^A-Za-z0-9]', '', rec['id'])[:8]}"


def safe(s, n=100):
    """For the command line the user copies: only harmless characters and letters like ü stay."""
    return re.sub(r"\s+", " ", re.sub(r"[^\wÀ-ÖØ-öø-ž +#.,/()&-]", " ", str(s), flags=re.A)).strip()[:n]


def city(rec):
    """The place on the card. A German job that is also open elsewhere shows its German place: "Paris ; Munich ; France ; Germany" -> "Munich"."""
    where = rec.get("where") or ""
    spots = [x.strip() for x in re.split(r"[;|]", where)]
    first = next((x for x in spots if x), PLACE[rec["w"]])
    if rec["w"] != "DE":
        return first
    german = {x: [m["land"] for m in core.GERMANY.finditer(x.translate(PLAIN))] for x in spots}           # None in a list = a city
    # Ashby names all places and then their countries in the same order, so the country of a small first town is known. run.make() cuts at 120
    land = spots[len(spots) // 2] if rec.get("s") == "as" and len(spots) % 2 == 0 and len(where) < 120 else ""
    if german.get(first) or german.get(land) or re.search(r"\bDE\b", first):
        return first
    return next((x for x in spots if None in german[x]), None) or next((x for x in spots if german[x]), first)


def near(rec):
    """The place for the website: outside Europe always with its country"""
    x = city(rec)
    land = core.world(x)[:1] if rec["w"] == "WW" else []
    name = core.WORLD[land[0]] if land else ""
    return x if not name or re.search(rf"(?i)\b{name}\b|\bunited states\b" if name == "USA" else rf"(?i)\b{name}\b", x) else f"{x}, {name}"


def abroad(where, there=core.abroad):
    """Only the places in the rest of Europe and the Emirates, or with there=core.world the ones outside Europe: "New York ; London" -> "London". Ashby names all places, then their countries: "Derby ; United Kingdom" -> "Derby, United Kingdom"."""
    spots = [x.strip() for x in re.split(r"[;|]", where)]
    half, out = len(spots) // 2, []
    for i, x in enumerate(spots):
        if there(x):
            near = spots[i - half] if len(spots) % 2 == 0 and i >= half and x in core.COUNTRY.values() else ""
            out.append(f"{near}, {x}" if near and not there(near) and not core.vague(near) else x)
    return " ; ".join(dict.fromkeys(out)) or where


def town(rec):
    """The German city alone: "Munich, Bavaria, Germany" -> "Munich". Empty when it is not sure."""
    where = rec.get("where") or ""
    known = next((m for m in core.GERMANY.finditer(where.translate(PLAIN)) if not m["land"]), None)
    if known:
        return where[known.start():known.end()]
    names = {re.split(r"[/(]", x)[0].strip() for x in re.split(r"[;|,]", where) if not core.vague(x) and not core.GERMANY.search(x.translate(PLAIN))}
    # a town that is not in core.GERMANY counts only when no other place is named
    return names.pop() if len(names) == 1 and where.count(";") < 2 and not re.search(r"(?i)\d|\b(remote|europe\w*|emea|eu)\b", where) else ""


def link(rec):
    return line(rec["u"], 400) if re.match(r"https?://", rec["u"] or "") else "-"


def notes(rec, applied):
    out = [x for x in (rec.get("why") or []) if x != "ad in German"]
    good = (["ad in German"] if "ad in German" in (rec.get("why") or []) else []) + ([f"posted {rec['d']}"] if rec.get("d") else [])
    good += ["remote in Europe: check country and contract"] if rec["w"] == "EU" else []
    good += ["the ad offers help with a visa or moving"] if rec.get("visa") == "help" else []
    far = rec["w"] == "WW"
    good += [f"the company has sponsored work visas before ({', '.join(core.WORLD[x] for x in rec['sponsor'])}): ask whether it does for this job" if far else f"on the public list of visa sponsors ({', '.join(rec['sponsor'])})"] if rec.get("sponsor") else []
    good += [f"also in: {', '.join(line(x, 40) for x in rec['also'][:6])}"] if rec.get("also") else []
    good += [f"you applied to this company before: {line(applied, 120)}"] if applied else []
    return out, good


def head(rec):
    return f"{rec['score']} · {line(rec['t'], 90)} · {line(rec['c'], 40)} · {line(city(rec), 40)}"


def body(rec, applied):
    ai, (gaps, good) = rec.get("ai"), notes(rec, applied)
    out = [f"{'Good fit' if rec['v'] == 'good fit' else 'Small gap' if rec['v'] == 'gap' else 'Unsure'}. "
           + (f"AI check: {ai['fit']}. {line(ai['summary'], 300)}" if ai else "Without AI check."), ""]
    out += ["Why: " + " · ".join(f"{s} \"{line(q, 160)}\"" for s, q in ai["reasons"])] if ai and ai["reasons"] else ["Skills: " + ", ".join(rec.get("own") or ["-"])]
    found = gaps + [f"{line(w, 80)} \"{line(q, 160)}\"" for w, q in (ai["gaps"] if ai else [])]
    out += ["Gaps: " + (" · ".join(found) or "none"), "Good to know: " + (" · ".join(good) or "-"), "", "Apply: " + link(rec)]
    return "\n".join(out)


def command(rec):
    """--local-city is an option for Germany only, and only with a real city."""
    spot = safe(town(rec), 50) if rec["w"] == "DE" else ""
    return (f'python3 make_application.py new --ad jobs_{slug(rec)}.txt --name {slug(rec)} --company "{safe(rec["c"], 60)}" --role "{safe(rec["t"])}" '
            f'--market {MARKET[rec["w"]]}' + (f' --local-city "{spot}"' if spot else ""))


def single(rec, applied, text):
    return head(rec), body(rec, applied) + "\n\nKit (copy the attached file into the folder generic/ first):\n" + command(rec) + "\n", {f"jobs_{slug(rec)}.txt": text} if text else {}


def many(recs, applied):
    return "\n\n".join(f"{n}. {head(r)}\n{body(r, applied(r))}" for n, r in enumerate(recs, 1))
