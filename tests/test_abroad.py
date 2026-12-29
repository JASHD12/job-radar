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
    return {"s": "gh", "b": "a", "id": str(i), "t": f"Backend Engineer {i}", "c": "Acorn", "w": w, "where": {"DE": "Berlin", "IN": "Pune", "AB": "London", "WW": "Austin, TX"}[w], "v": "good fit", "score": 50, "why": [], "has": ["Python"], "miss": [], "d": "",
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
    assert page.shown(both) == page.shown(me(p, near)) != [] and {r["w"] for _, r in page.shown(both, "AB")} == {"AB"} and len(page.shown(both, "AB")) == 30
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
    firm, = json.loads(page.companies(m, page.shown(m) + page.shown(m, "AB")[:1]))["companies"]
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


def test_worldwide_places():
    for where, want in {"San Francisco, CA": ["US"], "US - Foster City, CA": ["US"], "Berlin, CT": ["US"], "Melbourne, FL": ["US"], "Vancouver, WA": ["US"], "Ontario, CA": ["US"], "Austin, TX ; Toronto, ON": ["US", "CA"], "London, Ontario": ["CA"],
                        "Sydney, NSW": ["AU"], "Auckland, New Zealand": ["NZ"], "Singapore": ["SG"], "Taiwan, Taipei": ["TW"], "Seoul": ["KR"], "United States": ["US"], "Hybrid ; San Francisco": ["US"], "Remote ; New York": ["US"],
                        "Remote": [], "Remote - US": [], "Remote ; United States": [], "Remote, Singapore": [], "USA - Remote": [], "Tel Aviv, IL": [], "Tbilisi, Georgia": [], "San Jose, Costa Rica": [], "Mexico City, Mexico": []}.items():
        assert core.world(where) == want, where
        assert core.place(where) == ("WW" if want else None), where
    assert [core.place(x) for x in ("New York ; London", "Pune ; Austin, TX", "Berlin ; San Francisco")] == ["AB", "IN", "DE"]               # nearer places win
    assert letter.abroad("Mexico City ; Derby ; Austin, TX", core.world) == "Austin, TX"
    assert [letter.near(job(1, "WW", where=x)) for x in ("Austin, TX", "Austin, USA", "Singapore", "Toronto, Ontario")] == ["Austin, TX, USA", "Austin, USA", "Singapore", "Toronto, Ontario, Canada"]


def test_worldwide_visa():
    for line, want in {"We sponsor visas": "help", "We will not sponsor visas for this role": "no", "Must be authorized to work in the United States without sponsorship": "no", "This role is not able to offer employment visa sponsorship": "no",
                       "Applicants must be U.S. citizens": "no", "U.S. Citizenship is required": "no", "Active Secret clearance needed": "no", "This position is subject to ITAR": "no", "Ability to obtain and maintain a U.S. security clearance": "no",
                       "We do not discriminate on the basis of race, citizenship status or age": "", "Sponsorship is *not* available for this role": "no", "*VISA Sponsorship:*\n\nNo": "no", "*VISA Sponsorship:*\n\nYes": "help", "*VISA Sponsorship:*\n\n*Travel Requirements:*": "", "US National Base Pay Range: $1": "", "Requires permanent work authorization in the United States": "no", "Needs to be a US citizen": "no",
                       "Employees for this position will not be sponsored for work authorization": "no", "The Company may not be able to employ candidates who have work authorization related to certain U.S. visa categories, or support future H-1B sponsorship": "no",
                       "You like good code": "", "We sponsor open source projects": ""}.items():
        assert core.visa(line, True) == want, line
    assert core.visa("You must be authorized to work in the United States") == ""                                  # for a job in London it says nothing


def test_worldwide_only_with_a_sign(monkeypatch, folder):
    monkeypatch.setattr(page, "sponsors", lambda: {"US": {"birch"}, "CA": {"acorn"}})
    ads = [(3, "Austin, TX", ""), (3, "Austin, TX", "We sponsor visas."), (3, "Toronto, ON", ""), (3, "Toronto, ON", "You must be authorized to work in Canada."), (31, "Austin, TX", "We sponsor visas."), (3, "Remote - US", "We sponsor visas.")]
    jobs = [{"id": i, "title": "Backend Engineer", "first_published": sites.before(d), "location": {"name": w}, "absolute_url": "https://example.com"} for i, (d, w, _) in enumerate(ads)]
    monkeypatch.setattr(sources, "call", lambda system, url, etag=None: ({"jobs": jobs} if url.endswith("/jobs") else {"content": AD + f"\n<p>{ads[int(url.split('/')[-1].split('?')[0])][2]}</p>"}, None))
    p = core.profile(core.read_kit(folder))
    read = lambda group, firm: sources.read_board(p, sources.Board("gh", "x", firm, group, "-"), {}, set())
    r = read("all", "Acorn")
    assert [(j.id, spot) for j, spot, *_ in r.new] == [("1", "WW"), ("2", "WW")] and r.outside == ["0", "3"] and r.old == ["4"]
    assert [j.id for j, *_ in read("all", "Birch Inc").new] == ["0", "1"] and not read("europe", "Birch").new         # no outsourcing firms
    v, _, why, *_ = core.judge(p, "Backend Engineer", AD + "\nU.S. citizenship is required", "WW")
    assert v == "long shot" and "no visa" in why
    rec = page.few([("gh/a/1", {**job(1, "WW", c="Birch"), "match": 5})])[0][1]
    assert rec["sponsor"] == ["US"] and any("has sponsored work visas before (USA): ask" in x for x in letter.notes({**rec, "also": None}, "")[1])
    assert not run.Run.rise(me(p, {}), {"w": "WW", "v": "good fit"})


def test_the_lists_of_sponsors_worldwide():
    lists = page.sponsors()
    names = {run.plain(b.name or b.token) for b in sources.companies(HERE.parent / "data/companies.txt")} | {run.plain(n) for n in sites.ours().values()}
    assert all(len(lists[x]) > n and not lists[x] - names for x, n in (("US", 500), ("CA", 50), ("AU", 200)))
    assert 300 < len(sites.ours("ww")) < len(sites.ours())


def test_new_places_need_one_new_look():
    saved, seen = {}, {"1": ["2026-12-01", ""], "2": ["2026-12-01", ""]}
    st = types.SimpleNamespace(seen=lambda s, b: dict(saved.get(b, seen)), save_seen=lambda s, b, x: saved.update({b: x}))
    m = types.SimpleNamespace(st=st, jobs={"sm/a/1": {}}, boards={"sm/a": {"read": "x", "full": "y"}, "gh/a": {"read": "x"}})
    run.Run.forget(m, "sm/a"), run.Run.forget(m, "gh/a")
    assert set(saved["a"]) == {"1"} and m.boards["sm/a"]["full"] == ""
    saved.clear()
    run.Run.forget(m, "sm/a")
    assert not saved                                             # only once
