"""How good is the order of the list? Only for your own computer, with the full kit: PYTHONPATH=. python3 tests/measure.py <kit.zip> [reading.json]
Reads all boards once (about 80 seconds) and asks: where would the jobs stand that the owner applied to, if the kit did not know that company yet?
With a second name the reading is kept in that file and used again: so two rules can be compared on the same jobs."""
import bisect, collections, concurrent.futures, datetime, json, pathlib, re, sys
import yaml
from radar import core, sources
from radar.match import Match

ORDER = {"good fit": 2, "gap": 1, "unsure": 0, "long shot": -9}
kit = core.read_kit(sys.argv[1])
p, since = core.profile(kit), str(datetime.date.today() - datetime.timedelta(days=30))
plain = lambda c: re.sub(r"\W+|\b(?:gmbh|ag|se|inc|ltd|limited)\b", "", c.lower())


def judged(title, text, where, company):
    v, score, why, has, miss = core.judge(p, title, text, where, company)
    return {"t": title, "c": company, "w": where, "v": v, "score": score, "why": why, "has": sorted(has), "miss": sorted(miss)}


store = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else None
if store and store.exists():
    rows = json.loads(store.read_text(encoding="utf-8"))
else:
    boards, place = collections.defaultdict(list), sources.place
    sources.place = lambda *a: None if (spot := place(*a)) in core.FAR else spot                               # jobs abroad have no part in this order: their ads are not even read
    for b in sources.companies("data/companies.txt"):
        if not b.token.startswith(("ab-", "ww-")):
            boards[b.system].append(b)
    pools = [concurrent.futures.ThreadPoolExecutor(8) for _ in boards]
    read = [f.result() for f in [pool.submit(sources.read_board, p, b, {}, set(), since) for pool, x in zip(pools, boards.values()) for b in x]]
    rows = [(w, t, c, text) for r in read for _, w, t, c, _, text in r.new]
    print("not read:", [f"{r.board.system}/{r.board.token}: {r.error}" for r in read if r.state == "error"], "and", sum(len(r.late) for r in read), "ads")
    if store:
        store.write_text(json.dumps(rows), encoding="utf-8")
jobs = [{"t": t, "c": c, "w": w} if text is None or core.title_out(p, t, c) else judged(t, text, w, c) for w, t, c, text in rows]
page = {core.same_job(r["w"], r["c"], r["t"]): r for r in jobs if ORDER.get(r.get("v"), -9) >= 0 and (r["v"] == "good fit" or r["score"] >= 30)}
mine = {(plain(c), core.same_job("", "", r)[2]) for c, r in p["applied"]}
page = [r for k, r in page.items() if (plain(r["c"]), k[2]) not in mine]
now, before = Match(p, jobs), lambda r, _: ORDER[r["v"]] * 1000 + r["score"]
after = lambda r, m: m.points(r)[0] if ORDER[r["v"]] >= 0 else -1

saved = collections.defaultdict(list)                            # company -> its saved ads
for raw in kit["content"].values():
    try:
        m = (yaml.load(raw, core.LOADER) or {}).get("meta") or {}
    except Exception:
        continue
    text = kit["ads"].get(m.get("ad"), "")
    head, _, body = text.partition("\n\n")
    text = body if len(head.split()) < 80 else text              # without the notes at the top
    if m.get("role") and len(text.split()) > 80 and not core.STUDENT.search(str(m["role"])):
        saved[plain(str(m["company"]))].append((judged(str(m["role"]), text, "DE", str(m["company"])), m["ad"]))
places = {"old score": [], "match": []}
for company, ads in saved.items():                               # the kit without this company
    lost = collections.Counter(s for _, ad in ads for s in set().union(*core.found(p, kit["ads"][ad])))
    less = {**p, "applied": [x for x in p["applied"] if plain(x[0]) != company], "df": p["df"] - lost, "n": p["n"] - len(ads)}
    m = Match(less, jobs)
    for name, f in (("old score", before), ("match", after)):
        line = sorted(f(r, m) for r in page)
        places[name] += [(bisect.bisect_left(line, f(r, m)) + bisect.bisect_right(line, f(r, m))) / 2 / len(line) for r, _ in ads]
print(f"{len(jobs)} jobs of 30 days, {len(page)} on the page, {len(places['match'])} saved ads")
for name, x in places.items():
    print(f"{name:10} mean place {sum(x) / len(x):.3f} (1 = top) | in the best tenth {sum(v >= 0.9 for v in x) / len(x):.1%} | in the best third {sum(v >= 0.667 for v in x) / len(x):.1%}")
for r in page:
    r["m"], r["near"] = now.points(r)
for n, r in enumerate(sorted(page, key=lambda r: (-r["m"], r["t"]))[:50], 1):
    print(f"{n:3} {r['m']:3} {r['v']:8} {r['w']} {r['t'][:60]} | {r['c'][:16]} | {'; '.join(r['why'])[:40]} | near {r['near'][0]:.2f} {r['near'][1][:32]}")
