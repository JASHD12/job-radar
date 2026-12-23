"""Order learned from the kit, applications, new jobs, new rules for stored jobs, closed jobs, timer."""
import datetime, os, pathlib, shutil, subprocess, sys, types
import pytest, yaml
from radar import core, health, kit, page, sources, state
from radar.match import Match
from test_all import AD, NO_MAIL, folder, ready, world

OWN = lambda word: AD.partition("\n")[2] + " " + " ".join(f"{word}{i}" for i in range(90))        # an ad with its own words


def kit_with(w, to, applied):
    shutil.copytree(w.folder, to)
    for f in (to / "content").glob("*.yaml"):
        f.unlink()
    for i, (company, role) in enumerate(applied):
        (to / f"content/cv_{i}.yaml").write_text(yaml.safe_dump({"meta": {"company": company, "role": role}}))
    return to


def test_new_kit_changes_the_order(world, tmp_path):
    w = world
    ready(w)
    w.post("acme", 20, "Cloud Engineer")
    w.radar()
    a, b = w.page()["jobs"]
    assert (a["title"], b["title"]) == ("Backend Engineer", "Cloud Engineer") and a["score"] > b["score"] and a["like"].startswith("Backend Engineer")
    w.radar("kit", "send", str(kit_with(w, tmp_path / "new", [("Example 9 GmbH", "Cloud Engineer (m/w/d)")])))
    assert "kit: accepted" in w.radar()
    a, b = w.page()["jobs"]
    assert (a["title"], b["title"]) == ("Cloud Engineer", "Backend Engineer") and a["score"] > 60 and a["like"].startswith("Cloud Engineer")


def test_a_strange_kit_gets_a_clear_answer(monkeypatch, folder):
    def broken(*_):
        raise TypeError("private text")
    monkeypatch.setattr(core, "profile", broken)
    with pytest.raises(core.Held, match=r"^the kit cannot be read \(TypeError\)$"):
        kit.send(str(folder))


def test_an_application_closes_only_its_own_ad(world, tmp_path):
    w = world
    w.jobs["acme"] = {}
    w.post("acme", 30, "Platform Engineer", text=OWN("red"))
    w.post("acme", 31, "Platform Engineer", text=OWN("blue"), where="Munich, Germany")
    w.post("acme", 32, "Data Engineer", text=OWN("green"))
    w.post("acme", 33, "Data Engineer", text=OWN("gruen") + "<p>" + "Wir sind ein Team und du bist der Mensch, mit dem wir die Software für unsere Kunden bauen. " * 12)       # its German copy
    ready(w)
    new = kit_with(w, tmp_path / "new", [("Acme GmbH", "Platform Engineer"), ("Acme GmbH", "Data Platform Engineer")])
    for word in ("red", "green"):
        (new / f"jobs_{word}.txt").write_text("Notes of the agent\n\n" + core.clean(OWN(word)))
    w.radar("kit", "send", str(new))
    assert "kit: accepted" in w.radar()
    assert {j["title"]: (j["applied"], j["city"]) for j in w.page()["jobs"]} == {"Data Engineer": (True, "Berlin, Germany"), "Platform Engineer": (False, "Munich, Germany")}


def test_what_is_new_on_the_page(world, tmp_path):
    w = world
    w.post("acme", 9, "Kafka Engineer", text=AD + "\n<li>8+ years of professional experience</li>")
    ready(w)
    (w.repo / "data/companies.txt").write_text("gh europe DE acme=Acme late=Late\ngh all - big=Big\n")
    w.post("late", 1, "Data Engineer", "2026-12-10")
    w.radar()
    new = lambda: {j["title"]: not j["open"] for j in w.page()["jobs"]}
    assert new() == {"Backend Engineer": False, "Data Engineer": True}         # a company that joined later
    more = kit_with(w, tmp_path / "more", [("Example 9 GmbH", "Backend Engineer")])
    bank = more / "experience_bank.yaml"
    jobs = yaml.safe_load(bank.read_text())
    jobs["jobs"][0]["date"] = "Jan 2019 - today"
    bank.write_text(yaml.safe_dump(jobs, allow_unicode=True, sort_keys=False))
    w.radar("kit", "send", str(more))
    assert "kit: accepted" in w.radar() and new() == {"Backend Engineer": False, "Data Engineer": True, "Kafka Engineer": True}       # a new kit opened this one


def test_one_entry_for_all_postings_of_a_job(folder):
    job = {"t": "Backend Engineer", "c": "A", "w": "DE", "v": "good fit", "score": 50, "why": [], "has": [], "miss": [], "first": state.stamp()}
    p = core.profile(core.read_kit(folder))

    def entry(**postings):
        jobs = {k: {**job, "s": "gh", "b": "a", "id": k, "where": f"City {k}, Germany", "u": f"https://example.com/{k}", **v} for k, v in postings.items()}
        (_, rec), = page.shown(types.SimpleNamespace(p=p, cfg={"mail": {"daily_min_score": 30}, "page": {"days": 30}}, jobs=jobs, list={"gh/a"}, group=lambda r: "one"))
        return rec
    rec = entry(a={"ai": {"fit": "weak"}}, b={})
    assert rec["ai"] == {"fit": "weak"} and rec["more"] == [("City b, Germany", "https://example.com/b")]          # one AI answer counts for all cities
    mine, german = {"applied": True}, {"german": True, "v": "gap"}
    assert entry(a=mine, b=german)["applied"] and entry(a={**german, **mine}, b={})["applied"]        # the same job in the other language
    rec = entry(a=mine, b=german, c={})
    assert not rec["applied"] and rec["id"] == "c" and rec["more"] == []         # another posting with the same title


def test_new_rules_reach_stored_jobs(world):
    w = world
    ready(w)
    day = w.page()["kit"]
    rules = w.repo / "radar/core.py"
    rules.write_text(rules.read_text().replace('OUT = re.compile(r"(?ix)\\b(', 'OUT = re.compile(r"(?ix)\\b(backend|'))
    assert "kit: accepted" in w.radar(minutes=24 * 60) and w.page()["jobs"] == [] and w.page()["kit"] == day        # new rules are no new kit


def test_closed_job_opens_again(world):
    w = world
    ready(w)
    job = w.jobs["acme"].pop(1)
    w.radar(), w.radar()
    assert w.page()["jobs"] == []
    w.jobs["acme"][1] = job
    w.radar()
    assert [j["title"] for j in w.page()["jobs"]] == ["Backend Engineer"]


def test_a_company_that_left_the_list_leaves_the_page(world):
    w = world
    ready(w)
    companies = w.repo / "data/companies.txt"
    before = companies.read_text()
    companies.write_text("\n".join(x.replace(" acme=Acme", "") for x in before.splitlines()) + "\n")
    w.radar()
    assert w.page()["jobs"] == []
    companies.write_text(before)                                 # back again: so are its jobs
    w.radar()
    assert [j["title"] for j in w.page()["jobs"]] == ["Backend Engineer"]


def test_one_commit_per_search(world):
    w = world
    ready(w)
    count = lambda: int(w.git(["rev-list", "--count", "state"], w.top / "server.git"))
    w.radar(env=NO_MAIL)
    before = count()
    w.radar(env=NO_MAIL)
    assert count() == before + 1


def test_match(folder):
    p = {**core.profile(core.read_kit(folder)), "n": 100, "df": core.collections.Counter(Python=90, Java=60, Jira=2), "applied": [("A", "Backend Engineer (m/w/d)"), ("B", "Working Student Sales")]}
    jobs = [{"t": t, "v": "good fit", "has": h, "miss": []} for t, h in [("Backend Engineer", ["Python", "Java"]), ("Office Tools Engineer", ["Jira"])] for _ in range(60)]
    m = Match(p, jobs)
    (close, near), (far, _) = m.points(jobs[0]), m.points(jobs[-1])
    assert close > far + 40 and near[1:] == ["Backend Engineer (m/w/d)", "A"] and m.points({**jobs[0], "v": "gap"})[0] == close - 15
    empty = Match({**p, "applied": [], "n": 0}, [])              # nothing to learn from: every job gets the middle
    assert empty.points({"t": "Backend Engineer", "v": "unsure"})[0] >= 0 and empty.points(jobs[0])[1] == [0, "", ""]


def test_all_pages_once_a_day(monkeypatch, folder):
    def call(system, url):
        start = int(url.partition("&start=")[2].partition("&")[0])
        return {"data": {"count": 150, "positions": [{"id": f"de{i}", "name": "Sales Manager", "locations": ["Berlin, Germany"], "postedTs": 1797897600} for i in range(start, min(150, start + 10))]}}, None
    monkeypatch.setattr(sources, "call", call)
    p, board, known = core.profile(core.read_kit(folder)), sources.Board("ef", "infineon-de", "X", "all", "DE"), {f"de{i}" for i in range(150)}
    full, quick = sources.read_board(p, board, {}, known), sources.read_board(p, board, {"no tag": ""}, known)
    assert (full.complete, len(full.ids), quick.complete, len(quick.ids)) == (True, 150, False, 10)


def test_timer(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "x"), monkeypatch.setenv("GITHUB_REPOSITORY", "a/b")
    at = lambda hours: state.stamp(state.now() - datetime.timedelta(hours=hours))
    for runs, want in (([], ["start"]), ([("waiting", .1)], []), ([("completed", .1)], ["start"]), ([("waiting", 2)], ["cancel", "start"]), ([("waiting", 2), ("queued", .2)], ["cancel"])):
        done = []

        def api(method, path, body=None):
            if method == "GET":
                return {"workflow_runs": [{"id": 1, "status": s, "created_at": at(h)} for s, h in runs]}
            done.append("cancel" if path.endswith("/cancel") else "start")
        monkeypatch.setattr(health, "api", api)
        health.start_timer()
        assert done == want


@pytest.mark.skipif(sys.platform != "linux", reason="the step runs on GitHub's Linux")
@pytest.mark.parametrize("minutes, deaf, code, started", [(1, 0, 0, 0), (15, 0, 0, 2), (15, 4, 0, 2), (15, 99, 1, 0)], ids=["no wait timer", "good", "GitHub deaf for a while", "GitHub deaf"])
def test_timer_step(tmp_path, minutes, deaf, code, started):
    """The shell step of timer.yml with a stand-in for gh."""
    step = yaml.safe_load((pathlib.Path(__file__).parents[1] / ".github/workflows/timer.yml").read_text())["jobs"]["next"]["steps"][0]["run"]
    for name, text in (("sleep", ""), ("gh", f"""echo x >> tries; [ $(wc -l < tries) -gt {deaf} ] || {{ echo '{{"message": "x"}}'; exit 1; }}
case "$*" in *created_at*) echo {state.stamp(state.now() - datetime.timedelta(minutes=minutes))};; *ref=main*) echo "$*" >> started;; esac""")):
        (tmp_path / name).write_text("#!/bin/sh\n" + text + "\n")
        (tmp_path / name).chmod(0o755)
    r = subprocess.run(["bash", "-e", "-c", step], cwd=tmp_path, capture_output=True, text=True, env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "GH_REPO": "a/b", "GITHUB_RUN_ID": "1"})
    calls = (tmp_path / "started").read_text().split("\n")[:-1] if (tmp_path / "started").exists() else []
    assert (r.returncode, len(calls), "::warning::" in r.stdout, "::error::" in r.stdout) == (code, started, minutes == 1, code == 1), r.stdout + r.stderr
