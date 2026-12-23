"""Jobs in the rest of Europe and the Emirates, place code "AB": a file and a filter of their own, and nothing of them in the normal list."""
import json, types
from radar import core, letter, page, run, sites, sources, state
from radar.vault import Vault
from test_all import AD, HERE, KEY, folder, ready, world


def me(p, jobs, boards=("gh/a",)):
    """Only what page.py needs"""
    return types.SimpleNamespace(p=p, cfg={"mail": {"daily_min_score": 30}, "page": {"days": 30}}, jobs=jobs, list={n: sources.Board(*n.split("/"), "Acorn", "all", "-") for n in boards}, boards={},
                                 group=lambda r: "|".join(core.same_job(r["w"], r["c"], r["t"])))


def job(i, w="AB", **more):
    return {"s": "gh", "b": "a", "id": str(i), "t": f"Backend Engineer {i}", "c": "Acorn", "w": w, "where": {"DE": "Berlin", "IN": "Pune", "AB": "London"}[w], "v": "good fit", "score": 50, "why": [], "has": ["Python"], "miss": [], "d": "",
            "first": state.stamp(), "u": f"https://example.com/{i}", **more}


def test_which_jobs_are_read(monkeypatch, folder):
    ads = [(3, "London"), (31, "London"), (31, "Berlin"), (3, "London ; Berlin"), (3, "Pune"), (3, "London, Ontario")]
    jobs = [{"id": i, "title": "Backend Engineer", "first_published": sites.before(d), "location": {"name": w}, "absolute_url": "https://example.com"} for i, (d, w) in enumerate(ads)]
    jobs.append({**jobs[0], "id": 9, "title": "Sales Manager"})
    monkeypatch.setattr(sources, "call", lambda system, url, etag=None: ({"jobs": jobs} if url.endswith("/jobs") else {"content": AD}, None))
    p = core.profile(core.read_kit(folder))
    read = lambda group: sources.read_board(p, sources.Board("gh", "x", "X", group, "-"), {}, set())
    r = read("all")
    assert [(j.id, spot) for j, spot, *_ in r.new] == [("0", "AB"), ("2", "DE"), ("3", "DE"), ("4", "IN")] and r.old == ["1"] and "9" in r.outside      # abroad only ads of the last 30 days, and no other titles in the memory
    assert [spot for _, spot, *_ in read("europe").new] == ["DE", "DE"]                                            # an outsourcing firm


def test_only_the_places_abroad():
    for where, want in {"New York ; London": "London", "Derby ; United Kingdom": "Derby, United Kingdom", "Paris ; Tokyo ; Dubai": "Paris ; Dubai", "Leeds ; Remote ; United Kingdom ; Canada": "Leeds ; United Kingdom", "Warsaw, Poland": "Warsaw, Poland"}.items():
        assert letter.abroad(where) == want


def test_the_normal_list_does_not_change(folder):
    p, day = core.profile(core.read_kit(folder)), "2026-12-01T08:00:00Z"
    near = {f"gh/a/{i}": job(i, w, has=h, first=state.stamp()) for i, w, h in ((1, "DE", ["Python"]), (2, "IN", ["Kafka", "Java"]), (3, "DE", ["Java"]))}
    near["gh/a/4"] = job(4, "DE", first=day)
    far = {f"gh/a/{i}": job(i, has=["Kafka"], first=day if i % 2 else state.stamp()) for i in range(10, 40)}
    both = me(p, {**far, **near})
    assert page.shown(both) == page.shown(me(p, near)) != [] and {r["w"] for _, r in page.shown(both, True)} == {"AB"} and len(page.shown(both, True)) == 30
    assert not run.Run.rise(both, {"w": "AB", "v": "good fit"}) and run.Run.rise(both, {"w": "DE", "v": "good fit"})      # no mail and no AI call


def test_the_best_jobs_abroad(monkeypatch):
    monkeypatch.setattr(page, "sponsors", lambda: {"UK": {"birch"}, "NL": {"cedar"}})
    row = lambda n, c, **more: (f"gh/a/{n}", {**job(n, c=c), "match": 1000 - n, **more})
    rows = [row(i, "Acorn", **({"visa": "help"} if i in (14, 15) else {})) for i in range(16)]
    best = page.few(rows)
    assert [int(r["id"]) for _, r in best] == [*range(8), 14, 15]                                                   # ten of a company, those with help for a visa first, shown in the order of the points
    rows = [row(i, f"Firm {i // 10}") for i in range(500)] + [row(600, "Birch Ltd"), row(601, "Cedar"), row(602, "Cedar", where="Amsterdam ; London")]
    best = {r["id"]: r for _, r in page.few(rows)}
    assert len(best) == 400 and "398" not in best and (best["600"]["sponsor"], best["602"]["sponsor"]) == (["UK"], ["NL"]) and "601" not in best         # Cedar is on the Dutch list only
    assert "on the public list of visa sponsors (UK)" in letter.notes({**best["600"], "also": None}, "")[1] and "the ad offers help with a visa or moving" in letter.notes({**job(1), "visa": "help", "also": None}, "")[1]


def test_the_list_of_sponsors():
    lists = page.sponsors()
    names = {run.plain(b.name or b.token) for b in sources.companies(HERE.parent / "data/companies.txt")} | {run.plain(n) for n in sites.ours().values()}
    assert {"UK", "NL"} <= set(lists) and all(len(lists[x]) > 200 and not lists[x] - names for x in ("UK", "NL"))          # only companies that we read


def test_reason_of_a_job_abroad(folder):
    p = core.profile(core.read_kit(folder))
    m = me(p, {"gh/a/1": job(1), "gh/a/2": job(2), "gh/a/3": job(3, v="long shot", why=["no visa"]), "gh/a/4": job(4, "DE", v="long shot", why=["8+ years"], score=1)})
    firm, = json.loads(page.companies(m, page.shown(m) + page.shown(m, True)[:1]))["companies"]
    assert (firm["open"], firm["page"]) == (4, 1) and [x[3] for x in firm["hidden"]] == ["8+ years", "only the best jobs abroad are shown", "no visa"]      # first the jobs in Germany and India


def test_a_whole_run(world):
    w = world
    w.post("big", 8, "Backend Engineer", where="London, United Kingdom", text=AD + "\n<p>We sponsor visas.</p>")
    w.post("big", 9, "Data Engineer", where="Dubai", text=AD + "\n<p>You must have the right to work in the UAE.</p>")
    w.post("acme", 9, "Data Engineer", where="London")
    ready(w)
    opened = lambda name: json.loads(Vault.from_password(KEY).page_open(w.git(["show", f"state:{name}"], w.top / "server.git")))
    box = str(w.top / "memory")                                  # a memory from before this file existed: it comes with the next search
    for args, cwd in (["clone", "-q", "-b", "state", str(w.top / "server.git"), box], None), (["rm", "-q", "abroad.page"], box), (["-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-qm", "x"], box), (["push", "-q"], box):
        w.git(args, cwd)
    w.post("big", 10, "Cloud Engineer", where="Zürich", text=AD)
    w.radar()
    assert opened("abroad.page")["all"] == 2
    w.post("big", 13, "Kafka Engineer", where="Oslo", text=AD)
    w.radar()
    assert opened("abroad.page")["all"] == 2                     # then every three hours
    w.radar(minutes=200)
    far = opened("abroad.page")
    assert far["all"] == 3 and [(j["title"], j["where"], j["visa"], j["city"]) for j in sorted(far["jobs"], key=lambda j: j["title"])] == [("Backend Engineer", "AB", "ad", "London, United Kingdom"), ("Cloud Engineer", "AB", "", "Zürich"), ("Kafka Engineer", "AB", "", "Oslo")]
    assert {j["where"] for j in w.page()["jobs"]} == {"DE"} and w.mails() == []
    big, = [f for f in opened("companies.page")["companies"] if f["name"] == "Big"]
    assert ("Data Engineer", "no visa") in [(x[0], x[3]) for x in big["hidden"]]
    w.radar(minutes=24 * 60)
    daily, = w.mails()
    assert "New since the last list: 0 jobs" in daily["text"] and "Cloud" not in daily["text"]
    w.post("big", 11, "Platform Engineer", where="Paris", text=AD)
    w.post("big", 12, "Platform Engineer", where="Munich", text=AD)
    w.radar(mode="dry-run")
    text = w.mails()[-1]["text"]
    assert "New jobs of the last 8 days: 3." in text and "Munich" not in text and text.count("https://") == 2 and "Paris" not in text             # Acme has two in Berlin, Big has one in Munich
