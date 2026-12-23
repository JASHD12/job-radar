"""All tests. The kit is made up; with RADAR_KIT=<zip> the checks use a real one (only on your own computer)."""
import base64, datetime, io, json, os, pathlib, shutil, subprocess, sys, zipfile
import pytest, yaml

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from made_up_kit import make
from radar import core, kit, letter, mail, sources
from radar.vault import Locked, Vault

KEY = "only-for-tests-0123456789-0123456789-abcdef"
START = datetime.datetime(2026, 12, 22, 8, 3, tzinfo=datetime.timezone.utc)     # a Tuesday, 09:03 in Berlin
PRIVATE = ["madeup", "acorn", "birch example", "visa holder", "langchain", "backend engineer", "platform engineer", "good fit", "long shot", "german a2", "acme"]
AD = ("We build software for people who care about good work and we would like to do it together with you. " * 5
      + "\n<li>Experience with Python, AWS, Docker, Kubernetes, SQL, Kafka, Terraform and React</li><li>2+ years of professional experience</li>")


@pytest.fixture(scope="session")
def folder(tmp_path_factory):
    return os.environ.get("RADAR_KIT") or make(tmp_path_factory.mktemp("kit"))


@pytest.mark.parametrize("part", ["rules", "slim", "damaged 1/2", "damaged 2/2"])
def test_checks(part, folder):
    r = subprocess.run([sys.executable, HERE / "checks.py", folder, *part.split()], env={**os.environ, "PYTHONPATH": os.pathsep.join([str(HERE.parent), *sys.path])}, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_vault():
    v = Vault.from_password(KEY)
    locked = Vault.from_public(v.public_text()).seal(b"secret text")
    assert v.open(locked) == b"secret text" and b"secret" not in locked and v.open(Vault.from_password(KEY).seal(b"")) == b""
    for bad in (Vault.from_password(KEY + "x").open, lambda _: v.open(locked[:-1]), lambda _: v.open(b""), lambda _: Vault.from_password("short"), lambda _: Vault.from_password(None)):
        with pytest.raises(Locked):
            bad(locked)


def test_page_lock():
    v = Vault.from_password(KEY)
    locked = v.page_seal(b"secret text", 4096)
    assert v.page_open(locked) == b"secret text" and len(locked) == len(v.page_seal(b"x" * 3000, 4096)) == 4096 + 28
    for bad in (Vault.from_password(KEY + "x").page_open, lambda _: v.page_open(locked[:-1]), lambda _: v.page_open(b"")):
        with pytest.raises(Locked):
            bad(locked)


def test_slow_kit():
    import time
    assert kit.judge_apart(b"", None, seconds=1, work=lambda *_: time.sleep(60)) == (None, "the check took too long")
    assert kit.judge_apart(b"", None, seconds=9, work=lambda *_: os._exit(1)) == (None, "the check crashed")


def test_command_line_is_harmless():
    rec = {"s": "as", "b": "x", "id": "1;rm", "t": 'Dev "$(touch x)" `id`; \n&& \u202e', "c": "A'cme\n$HOME", "w": "DE", "where": 'Ver"den`$HOME ü', "score": 5, "u": "javascript:1"}
    line = letter.command(rec)
    assert "\n" not in line and not set("$`;'\\|<>") & set(line) and line.count('"') == 6 and letter.link(rec) == "-"
    assert "\n" not in letter.head(rec)


@pytest.mark.parametrize("w, where, options", [
    ("DE", "Berlin", 'germany-fulltime --local-city "Berlin"'),
    ("DE", "Munich, Bavaria, Germany", 'germany-fulltime --local-city "Munich"'),
    ("DE", "Germany - Frankfurt am Main", 'germany-fulltime --local-city "Frankfurt"'),
    ("DE", "Hinterm Hauptbahnhof 3-5, 76137 Karlsruhe", 'germany-fulltime --local-city "Karlsruhe"'),
    ("DE", "München (DE) ; München (DE)", 'germany-fulltime --local-city "München"'),
    ("DE", "Paris ; Amsterdam ; Köln ; France ; Netherlands ; Germany", 'germany-fulltime --local-city "Köln"'),    # not "Paris, Germany"
    ("DE", "Pößneck", 'germany-fulltime --local-city "Pößneck"'),                                                  # small towns, not in core.GERMANY
    ("DE", "Verden, Niedersachsen, Germany", 'germany-fulltime --local-city "Verden"'),
    ("DE", "Metzingen / Riederich ; Germany", 'germany-fulltime --local-city "Metzingen"'),
    ("DE", "Remote - Germany", "germany-fulltime"),                                                                # not sure: no option
    ("DE", "Germany ; Austria ; Germany ; Austria", "germany-fulltime"),
    ("DE", "Europe - Remote ; Germany", "germany-fulltime"),
    ("DE", "Baden-Württemberg, Germany", "germany-fulltime"),
    ("DE", "Headquarter", "germany-fulltime"),
    ("DE", "84030, Germany", "germany-fulltime"),
    ("DE", "", "germany-fulltime"),
    ("IN", "Bengaluru, Karnataka, India", "india"),                                                                # an option for Germany only
    ("EU", "Remote in Europe", "global")])
def test_kit_command_names_only_a_german_city(w, where, options):
    line = letter.command({"id": "1", "t": "Softwareentwickler für KI", "c": "Bühler", "w": w, "where": where})
    assert line == f'python3 make_application.py new --ad jobs_b_hler_1.txt --name b_hler_1 --company "Bühler" --role "Softwareentwickler für KI" --market {options}'


@pytest.mark.parametrize("s, w, where, shown", [
    ("as", "DE", "Paris ; Munich ; France ; Germany", "Munich"),
    ("as", "DE", "United Kingdom ; Germany ; United Kingdom ; Germany", "Germany"),                                # no city is named
    ("gh", "DE", "Amsterdam, Netherlands; Berlin, Germany; London, United Kingdom", "Berlin, Germany"),
    ("gh", "DE", "Remote, France; Remote, Germany", "Remote, Germany"),
    ("gh", "DE", "Hybrid ; Munich, Germany", "Munich, Germany"),
    ("lv", "DE", "Lisbon ; Lisbon ; Frankfurt", "Frankfurt"),
    ("as", "DE", "Metzingen / Riederich ; Bielefeld ; Germany ; Germany", "Metzingen / Riederich"),                # a small German town stays
    ("sr", "DE", "Pößneck", "Pößneck"),
    ("as", "DE", "Germany (remote) ; Berlin Office ; Germany ; Germany", "Germany (remote)"),                      # it names Germany already
    ("as", "DE", "DE Remote ; Berlin ; Germany ; Germany", "DE Remote"),
    ("gh", "DE", "Berlin, Germany", "Berlin, Germany"),
    ("gh", "DE", "", "Germany"),
    ("gh", "IN", "London; Bengaluru, India", "London"),                                                            # only for jobs in Germany
    ("gh", "EU", "Remote, Europe; Berlin", "Remote, Europe")])
def test_card_shows_the_german_place(s, w, where, shown):
    assert letter.city({"s": s, "w": w, "where": where}) == shown


def test_one_broken_ad_does_not_stop_the_board(monkeypatch, folder):
    p, board = core.profile(core.read_kit(folder)), sources.Board("gh", "x", "X", "all", "DE")

    def call(system, url, etag=None):
        if url.endswith("/2"):
            raise OSError("404")
        return ({"content": AD} if url[-1].isdigit() else {"jobs": [{"id": i, "title": "Backend Engineer \ud83d", "location": {"name": "Berlin"}, "absolute_url": ""} for i in (1, 2, 3)]}), "tag"
    monkeypatch.setattr(sources, "call", call)
    r = sources.read_board(p, board, {}, set())
    assert (len(r.new), r.late, list(r.failed), r.state) == (2, {"2"}, ["2"], "ok")
    r.new[0][2].encode()


def test_group_europe_leaves_jobs_in_india_out(monkeypatch, folder):
    jobs = [{"id": i, "title": "Backend Engineer", "first_published": "2026-12-20", "location": {"name": w}, "absolute_url": "https://example.com"} for i, w in enumerate(("Berlin, Germany", "Pune, India", "Remote, Europe"))]
    monkeypatch.setattr(sources, "call", lambda system, url, etag=None: ({"jobs": jobs} if url.endswith("/jobs") else {"content": "x"}, None))
    p = core.profile(core.read_kit(folder))
    got = lambda group: [spot for _, spot, *_ in sources.read_board(p, sources.Board("gh", "x", "X", group, "-"), {}, set()).new]
    assert got("all") == ["DE", "IN", "EU"] and got("europe") == ["DE", "EU"]


def test_smartrecruiters_pages(monkeypatch):
    def call(system, url, etag=None):
        start = int(url.partition("&offset=")[2] or 0)
        n = 250 if "country=de" in url else 3
        return {"content": [{"id": f"{url[url.index('country=') + 8:][:2]}{i}", "name": "Engineer"} for i in range(start, min(n, start + 100))]}, "t"
    monkeypatch.setattr(sources, "call", call)
    board = sources.Board("sr", "x", "X", "all", "DE")
    assert [len(sources.listing(board, {}, known)[0]) for known in (set(), {"de99"}, {"de199"})] == [253, 103, 203]
    assert sources.listing(board, {}, set())[2] and not sources.listing(board, {}, {"de99"})[2]


def test_company_list():
    boards = sources.companies(HERE.parent / "data/companies.txt")
    assert len(boards) == len({(b.system, b.token) for b in boards}) > 300
    assert {b.group for b in boards} == {"all", "europe"} and {b.home for b in boards} <= {"DE", "IN", "EU", "-"} and {b.system for b in boards} == set(sources.SPACING)


class World:
    """A git server, a job site, a clock and a mailbox on this computer."""
    def __init__(self, top, folder):
        self.top, self.folder, self.now, self.logs, self.jobs, self.extra = top, folder, START, "", {}, {}
        self.git(["init", "-q", "--bare", str(top / "server.git")], top)
        self.repo = top / "repo"
        self.repo.mkdir()
        self.git(["init", "-q", "-b", "main"])
        self.git(["remote", "add", "origin", str(top / "server.git")])
        for name in ("radar", "tests"):
            shutil.copytree(HERE.parent / name, self.repo / name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(HERE.parent / "config.yaml", self.repo)
        (self.repo / "data").mkdir()
        (self.repo / "data/companies.txt").write_text("gh europe DE acme=Acme\ngh all - big=Big\n")
        (self.repo / "data/index.txt").write_text("# head\nelm=Elm\n")
        (top / "box").mkdir()
        self.post("acme", 1, "Backend Engineer", "2026-12-20")
        self.post("acme", 2, "Sales Manager", "2026-12-20")
        self.post("big", 7, "Platform Engineer", "2026-10-01", "Bengaluru, India")

    def git(self, args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.repo, check=True, capture_output=True).stdout

    def post(self, board, i, title, date=None, where="Berlin, Germany", text=AD):
        self.jobs.setdefault(board, {})[i] = (title, date or str(self.now.date()), where, text)

    def radar(self, *args, mode="normal", minutes=15, code=0, event="workflow_dispatch", env=(), **extra):
        self.now += datetime.timedelta(minutes=minutes)
        base = "https://boards-api.greenhouse.io/v1/boards"
        web = {f"{base}/{b}/jobs": {"jobs": [{"id": i, "title": t, "first_published": d, "location": {"name": w}, "absolute_url": f"https://example.com/{i}"} for i, (t, d, w, _) in jobs.items()]} for b, jobs in self.jobs.items()}
        web.update({f"{base}/{b}/jobs/{i}": {"content": x} for b, jobs in self.jobs.items() for i, (_, _, _, x) in jobs.items()})
        world = self.top / "world.json"
        world.write_text(json.dumps({"web": {**web, **self.extra}, "now": self.now.isoformat(), "mailbox": str(self.top / "box"), **extra}))
        secrets = {"RADAR_KEY": KEY, "MAIL_HOST": "x", "MAIL_USER": "me@example.com", "MAIL_PASSWORD": "x", "MAIL_TO": "me@example.com", "GITHUB_EVENT_NAME": event, "MODE": mode}
        clean = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_REPOSITORY", "ANTHROPIC_API_KEY", "RADAR_SHOW")}
        r = subprocess.run([sys.executable, "tests/fake.py", world, *(args or ["scan"])], cwd=self.repo, capture_output=True, text=True, timeout=100,
                           env={**clean, **secrets, **dict(env), "PYTHONHASHSEED": "0", "PYTHONPATH": os.pathsep.join([str(self.repo), *map(os.path.abspath, filter(None, sys.path))])})
        self.logs += r.stdout + r.stderr
        assert r.returncode == code, r.stdout + r.stderr
        return r.stdout

    def mails(self):
        """New mails since the last question."""
        files = sorted((self.top / "box").iterdir())
        new, self.read = files[getattr(self, "read", 0):], len(files)
        return [json.loads(f.read_text()) for f in new]


    def page(self):
        """What the website shows."""
        return json.loads(Vault.from_password(KEY).page_open(self.git(["show", "state:list.page"], self.top / "server.git")))


NO_MAIL = {"MAIL_HOST": "", "MAIL_PASSWORD": ""}


def stronger(folder, to, change):
    shutil.copytree(folder, to)
    f = to / "skills_bank.yaml"
    f.write_text(yaml.safe_dump(change(yaml.safe_load(f.read_text())), allow_unicode=True, sort_keys=False))
    return to


@pytest.fixture
def world(tmp_path, tmp_path_factory):
    return World(tmp_path, make(tmp_path_factory.mktemp("kit")))


def ready(w):
    w.radar(mode="setup")
    assert w.radar("kit", "send", str(w.folder)).strip() == "sent"
    w.radar(mode="first")
    w.radar()                                                    # the first daily list
    w.mails()


def test_whole_life(world, tmp_path):
    w = world
    assert "not set up yet" in w.radar(event="schedule", env={"RADAR_KEY": ""})
    w.radar(code=1)                                              # before the set-up: a clear message
    assert "mode setup" in w.logs
    assert "memory created" in w.radar(mode="setup") and [m["subject"] for m in w.mails()] == ["Job Radar: test mail"]
    assert "no accepted kit" in w.radar()
    assert w.radar("kit", "send", str(w.folder)).strip() == "sent"
    assert w.radar("kit", "send", str(w.folder)).strip() == "no change"
    assert "2 of 2" in w.radar(mode="doctor")
    assert "start mode first" in w.radar()
    w.mails()
    w.radar(mode="first")
    m, = w.mails()
    assert m["subject"] == "First list: the 1 best open jobs" and "Backend Engineer · Acme · Berlin" in m["text"] and "Platform" not in m["text"]

    daily, = [w.radar(), w.mails()][1]                           # the daily list comes also when it is empty
    assert daily["subject"].startswith("Daily list 2026-12-22: 0 jobs")
    w.radar(), w.radar()
    assert w.mails() == []

    w.post("acme", 3, "Platform Engineer (m/w/d)")               # a new job: exactly one mail with the ad
    w.post("acme", 4, "Platform Engineer", where="Munich, Germany")
    w.radar()
    m, = w.mails()
    assert "Platform Engineer" in m["subject"] and "Without AI check" in m["text"] and m["files"] == ["jobs_acme_3.txt"] and "make_application.py new --ad jobs_acme_3.txt" in m["text"]
    assert m["text"].count("Apply:") == 1 and "also in: Munich" in m["text"]
    w.radar(), w.radar()
    assert w.mails() == []

    w.post("acme", 5, "Data Engineer")                           # killed between saving and mailing: the mail still comes, once
    w.radar(code=9, mail="killed")
    assert w.mails() == []
    w.radar(mail="down")
    w.radar()
    m, = w.mails()
    assert "Data Engineer" in m["subject"]

    w.extra = {"https://boards-api.greenhouse.io/v1/boards/big/jobs": 500}      # one board is broken, the other goes on
    w.post("acme", 6, "Machine Learning Engineer")
    assert "'error': 1" in w.radar()
    assert len(w.mails()) == 1
    w.extra = {}

    # a damaged kit is held, the search goes on; the same reason gives no second mail; a good kit works again
    bad = stronger(w.folder, tmp_path / "bad", lambda s: dict(list(s.items())[:150]))
    w.radar("kit", "send", str(bad))
    w.post("acme", 8, "DevOps Engineer")
    assert "kit: held" in w.radar()
    note, job = sorted(w.mails(), key=lambda m: m["subject"] != "Kit needs attention")
    assert "known skills are gone" in note["text"] and "DevOps Engineer" in job["subject"]
    w.radar()
    assert w.mails() == []
    assert "kit: accepted" in w.radar(mode="accept-kit")
    w.radar("kit", "send", str(w.folder))
    assert "kit: accepted" in w.radar()

    # a new skill brings back a job whose title was dropped
    w.post("acme", 9, "PHP Developer")
    w.radar()
    assert w.mails() == []
    def learn(s):
        return {**s, "PHP": {"aliases": ["php"], "companies": ["acorn"]}}
    better = stronger(w.folder, tmp_path / "better", learn)
    claims = better / "claims_policy.yaml"
    claims.write_text(claims.read_text().replace("  PHP: never used\n", ""))
    w.radar("kit", "send", str(better))
    w.radar(), w.radar()
    m, = w.mails()
    assert "PHP Developer" in m["subject"]

    # a closed job, the next morning, the next Monday
    del w.jobs["acme"][9]
    w.radar(), w.radar()
    w.radar(minutes=24 * 60)
    assert [m["subject"][:21] for m in w.mails()] == ["Daily list 2026-12-23"]
    w.radar(minutes=24 * 60 * 5)
    assert [m["subject"][:12] for m in w.mails()] == ["Daily list 2", "Weekly check"]
    assert w.git(["rev-list", "--count", "state"], w.top / "server.git").strip() in (b"1", b"2")       # history forgotten
    w.radar()
    assert w.mails() == []
    leak(w)


def test_website_without_mail(world, tmp_path):
    w = world
    go = lambda **k: w.radar(env=NO_MAIL, **k)
    go(mode="setup")
    assert w.page()["jobs"] == []                                # the password can be tested at once
    w.radar("kit", "send", str(w.folder))
    go(mode="first")
    j, = w.page()["jobs"]
    assert (j["title"], j["company"], j["verdict"], j["where"], j["url"]) == ("Backend Engineer", "Acme", "good fit", "DE", "https://example.com/1") and "Python" in j["skills"] and w.page()["kit"] == "2026-12-22"
    w.post("acme", 3, "<img src=x> Platform Engineer")
    w.post("acme", 4, "<img src=x> Platform Engineer", where="Munich, Germany")
    go()
    j, = [j for j in w.page()["jobs"] if "Platform" in j["title"]]
    assert j["notes"] == [] and [name for name, url in j["more"]] == ["Munich, Germany"] and AD[:50] in Vault.from_password(KEY).page_open(w.git(["show", "state:" + j["text"]], w.top / "server.git")).decode()
    before = w.git(["rev-parse", "state:list.page"], w.top / "server.git")
    go()
    assert before == w.git(["rev-parse", "state:list.page"], w.top / "server.git")          # nothing new: the same file
    del w.jobs["acme"][1]
    go(), go()
    assert [j["title"] for j in w.page()["jobs"]] == ["<img src=x> Platform Engineer"]
    w.radar("kit", "send", str(stronger(w.folder, tmp_path / "bad", lambda s: dict(list(s.items())[:150]))))
    go()
    assert "known skills are gone" in w.page()["held"] and len(w.page()["jobs"]) == 1
    go(minutes=24 * 60 * 6)                                      # Monday: the clean-up needs no mail
    assert w.git(["rev-list", "--count", "state"], w.top / "server.git").strip() in (b"1", b"2")
    w.post("acme", 5, "Data Engineer")
    go()
    w.radar()                                                    # mail is switched on later: no old jobs
    assert w.mails() == []
    w.post("acme", 6, "Cloud Engineer")
    w.radar()
    m, = w.mails()
    assert "Cloud Engineer" in m["subject"]
    leak(w)


def test_memory_in_small_parts(world):
    """Jobs lie in small files by board: a new job rewrites only the file of its board. The old files, one per day, are taken over."""
    w, v, server = world, Vault.from_password(KEY), world.top / "server.git"
    files = lambda: {n: i for _, _, i, n in (x.replace("\t", " ").split(" ") for x in w.git(["ls-tree", "-r", "state", "jobs/"], server).decode().splitlines())}
    w.post("big", 8, "Cloud Engineer")
    ready(w)
    new = files()
    assert len(new) == 2 and all(n.endswith(".page") for n in new)
    w.post("acme", 3, "Data Engineer")
    w.radar()
    assert files().keys() == new.keys() and len(new.items() - files().items()) == 1
    before = {k: r for i in files().values() for k, r in json.loads(v.page_open(w.git(["cat-file", "blob", i], server))).items()}
    old = w.top / "old"
    w.git(["clone", "-q", "-b", "state", str(server), str(old)], w.top)
    shutil.rmtree(old / "jobs")
    (old / "jobs").mkdir()
    (old / "jobs/2026-12-22.enc").write_bytes(v.seal(json.dumps(before).encode()))
    for x in (["add", "-A"], ["-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-q", "-m", "old"], ["push", "-q", "origin", "state"]):
        w.git(x, old)
    w.radar()
    assert files().keys() == new.keys() and before == {k: r for i in files().values() for k, r in json.loads(v.page_open(w.git(["cat-file", "blob", i], server))).items()}


def test_points_stay_the_same_all_day(world):
    w = world
    w.post("acme", 3, "Data Engineer")
    ready(w)
    w.radar(minutes=24 * 60)
    points = lambda: {j["title"]: j["score"] for j in w.page()["jobs"]}
    before = points()
    for i in range(40, 60):
        w.post("acme", i, f"Kafka Engineer {i}", text=AD + "<p>Kafka, Kubernetes, Docker, SQL</p>")
    w.radar()
    assert len(points()) > len(before) >= 2 and before.items() <= points().items()
    w.radar(minutes=24 * 60)
    assert not before.items() <= points().items()                # the next day all jobs count


def test_many_jobs_give_one_mail(world):
    ready(world)
    for i, t in enumerate(("Backend", "Platform", "Data", "Machine Learning", "Cloud", "DevOps", "Site Reliability"), 20):
        world.post("acme", i, f"{t} Engineer")
    world.post("acme", 40, "Security Engineer")                  # unsure: only for the daily list
    world.radar()
    m, = world.mails()
    assert m["subject"] == "6 new jobs" and "Security" not in m["text"]        # "Backend" is known already
    world.radar(minutes=24 * 60)
    m, = world.mails()
    assert "1 jobs" in m["subject"] and "Security Engineer" in m["text"]
    leak(world)


def test_ai_decides(world):
    ready(world)
    w = world
    w.post("acme", 20, "Data Engineer")
    w.radar(ai="weak")                                           # good fit, but weak: daily list
    assert w.mails() == []
    w.post("acme", 21, "Security Engineer")
    w.radar(ai="strong")                                         # unsure, but strong: mail now
    m, = w.mails()
    assert "Security Engineer" in m["subject"] and "AI check: strong" in m["text"]
    w.post("acme", 22, "Security Engineer Cloud")
    for _ in range(4):
        w.radar(ai="none")                                       # no answer three times: daily list
    assert w.mails() == []
    w.radar(ai="none", minutes=24 * 60)
    m, = w.mails()
    assert "2 jobs" in m["subject"] and "Security Engineer Cloud" in m["text"]


def test_broken_text_and_strange_times(world):
    ready(world)
    w = world
    w.post("acme", 30, "Data Engineer")
    w.extra = {"https://boards-api.greenhouse.io/v1/boards/acme/jobs/30": 500}
    w.radar(), w.radar(), w.radar()
    assert w.mails() == []
    w.radar(), w.radar(event="schedule", minutes=5)
    assert "young enough" in w.logs
    assert w.mails() == []                                       # it waits for the daily list
    w.radar(minutes=24 * 60)
    m, = w.mails()
    assert "Data Engineer" in m["text"] and "no text" in m["text"]


def test_later_board_and_wrong_password(world):
    ready(world)
    w = world
    (w.repo / "data/companies.txt").write_text("gh europe DE acme=Acme late=Late\ngh all - big=Big\n")
    w.post("late", 1, "Data Engineer", "2026-12-10")
    w.radar()
    assert w.mails() == []
    w.radar(minutes=24 * 60)
    m, = w.mails()
    assert "Data Engineer · Late" in m["text"]
    w.radar(code=1, env={"RADAR_KEY": KEY + "other"})
    assert "does not belong" in w.logs
    assert "send the kit again" in w.radar(mode="setup", env={"RADAR_KEY": KEY + "other"})


def leak(w):
    """Everything on the server and in the logs, all commits, also forgotten ones: nothing private without the password."""
    server, v = w.top / "server.git", Vault.from_password(KEY)
    ids = [x.split()[0] for x in w.git(["cat-file", "--batch-check=%(objectname) %(objecttype)", "--batch-all-objects"], server).decode().splitlines() if x.endswith("blob")]
    names = w.git(["log", "--all", "--reflog", "--name-only", "--format=%an %ae %s"], server).decode()
    opened = 0
    for raw in [w.git(["cat-file", "blob", i], server) for i in ids] + [w.logs.encode(), names.encode()]:
        for key in (v.open, v.page_open):
            try:
                key(raw)
                opened += 1
                break
            except Locked:
                pass
        else:
            low = raw.decode("utf-8", "replace").lower()
            if low.startswith("gh\tacme\tok"):                       # doctor.tsv: titles that the job board itself shows to everybody
                continue
            assert not [p for p in PRIVATE if p in low and not (p == "acme" and ("seen/" in low or low.startswith("{") or "acme.tsv" in low))], low[:300]
    assert opened > 10
