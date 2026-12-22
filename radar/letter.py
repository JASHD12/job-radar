"""The texts of the e-mails. Titles, companies and cities come from strangers: line() keeps them on one line."""
import re
from .mail import line

PLACE = {"DE": "Germany", "IN": "India", "EU": "remote in Europe"}
MARKET = {"DE": "germany-fulltime", "IN": "india", "EU": "global"}


def slug(rec):
    name = re.sub(r"[^a-z0-9]+", "_", rec["c"].lower()).strip("_")[:30] or "company"
    return f"{name}_{re.sub(r'[^A-Za-z0-9]', '', rec['id'])[:8]}"


def safe(s, n=100):
    """For the command line the user copies: only harmless characters stay."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w +#.,/()&-]", " ", str(s), flags=re.A)).strip()[:n]


def city(rec):
    return next((x.strip() for x in re.split(r"[;|]", rec.get("where") or "") if x.strip()), PLACE[rec["w"]])


def link(rec):
    return line(rec["u"], 400) if re.match(r"https?://", rec["u"] or "") else "-"


def notes(rec, applied):
    out = [x for x in (rec.get("why") or []) if x != "ad in German"]
    good = (["ad in German"] if "ad in German" in (rec.get("why") or []) else []) + ([f"posted {rec['d']}"] if rec.get("d") else [])
    good += ["remote in Europe: check country and contract"] if rec["w"] == "EU" else []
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
    return (f'python3 make_application.py new --ad jobs_{slug(rec)}.txt --name {slug(rec)} --company "{safe(rec["c"], 60)}" --role "{safe(rec["t"])}" '
            f'--market {MARKET[rec["w"]]} --local-city "{safe(city(rec), 50)}"')


def single(rec, applied, text):
    return head(rec), body(rec, applied) + "\n\nKit (copy the attached file into the folder generic/ first):\n" + command(rec) + "\n", {f"jobs_{slug(rec)}.txt": text} if text else {}


def many(recs, applied):
    return "\n\n".join(f"{n}. {head(r)}\n{body(r, applied(r))}" for n, r in enumerate(recs, 1))
