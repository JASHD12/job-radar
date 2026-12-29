"""A made-up list for the browser test, sealed by the real page code: python3 tests/web/data.py FOLDER [text for a held kit]"""
import collections, datetime, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parents[2]))
from radar import page, sources
from radar.state import now, stamp
from radar.vault import Vault

out, v = pathlib.Path(sys.argv[1]), Vault.from_password("only-for-tests-0123456789-0123456789-abcdef")
TITLES = ["Backend Engineer", "Senior Machine Learning Engineer, Retrieval and Ranking", "<img src=x onerror=window.hacked=1> Platform Engineer", "Full-Stack Entwickler (m/w/d)", "Data Engineer", "Security Engineer"]
FIRMS = ["Acorn Example", "Birch Example", "Cedar Example Technologies", "Maple Example", "Willow Example"]

ago = lambda hours: stamp(now() - datetime.timedelta(hours=hours))         # no fixed dates: jobs older than 30 days leave the page


class Memory:
    vault = v

    def text_name(self, k):
        return f"texts/{v.code(k)}.page"


class Run:
    """Only what page.py needs."""
    st, client, status = Memory(), None, {"since": ago(47), "held": sys.argv[2] if len(sys.argv) > 2 else ""}
    cfg = {"mail": {"daily_min_score": 30}, "page": {"days": 30}}
    p = {"applied": [("Oak Example", "Backend Engineer"), ("Elm Example", "Data Engineer")], "n": 0, "df": collections.Counter(Scala=3), "proof": {"Python": 1, "Kafka": 1},
         "cvs": {m: {"swe": "Software Engineer", "ml": "Machine Learning Engineer"} for m in ("germany-fulltime", "india", "global")}}
    applied_to = staticmethod(lambda rec: "Data Engineer" if rec["c"].startswith("Birch") else "")
    group = staticmethod(lambda rec: rec["id"])
    run = {"first_done": ago(47)}
    jobs, boards = {}, {"as/broken": {"trouble": ago(50)}}
    list = {f"{s}/{b}": sources.Board(s, b, name, "all", "-") for s, b, name in (("as", "x", "Acorn Example"), ("gh", "x", "Birch Example"), ("as", "broken", "Rowan Example"), ("fh", "in-data", ""))}


(out / "texts").mkdir(parents=True, exist_ok=True)
for i in range(70):
    verdict, place = ["good fit", "gap", "unsure"][i % 3], i % 4 % 3
    Run.jobs[f"as/x/{i}"] = {
        "s": "gh" if i == 2 else "as", "b": "x", "id": f"id{i}", "t": TITLES[i % 6] + (f" {i}" if i > 5 else ""), "c": FIRMS[i % 5], "w": ["DE", "IN", "EU"][place], "where": ["Berlin, Germany", "Bengaluru, India", "Remote, Europe"][place],
        "d": ago(24 * (4 + i % 6))[:10] if i != 5 else "", "u": f"https://example.com/{i}" if i != 4 else "javascript:alert(1)", "first": stamp() if i < 10 else ago(48), "v": verdict, "score": 90 - i % 50, "applied": i == 6,
        "why": {"gap": ["6+ years"], "unsure": ["test or security role"]}.get(verdict, []), "own": ["Python", "Kafka"], "has": ["Kafka", "Python"], "miss": ["Elm", "Scala"] if i % 2 else [],
        "ai": {"fit": "strong", "summary": "Made-up sentence: strong backend overlap.", "reasons": [], "gaps": [("Scala", "x")]} if i % 7 == 0 else None}
    if i != 3:
        (out / f"texts/{v.code(f'as/x/{i}')}.page").write_bytes(v.page_seal(b"Backend Engineer\nWe build software. <script>window.hacked=1</script>\n" * 20))
Run.jobs["as/x/70"] = {**Run.jobs["as/x/1"], "where": "Pune, India", "u": "https://example.com/70"}                     # the same job in a second city
Run.jobs["fh/in-data/1"] = {**Run.jobs["as/x/8"], "s": "fh", "b": "in-data", "id": "1", "t": "Data Engineer from a list", "c": "Pine Example", "seen": ago(24)[:10]}      # a job of the second file
Run.jobs["as/x/80"] = {**Run.jobs["as/x/1"], "t": "<img src=x onerror=window.hacked=1> Staff Engineer", "v": "long shot", "why": ["8+ years"], "score": 70, "id": "id80", "u": "https://example.com/80"}
Run.jobs["as/x/81"] = {**Run.jobs["as/x/1"], "t": "Sales Manager", "v": None, "out": "title", "id": "id81", "u": "javascript:alert(1)"}
for i in range(15):                                              # abroad: 12 jobs of one company, two ads that offer help with a visa, one company on the public list
    firm, city, more = ("Oak Example", "Dublin, Ireland", {}) if i < 12 else ("Elm Example", "Zurich, Switzerland", {"visa": "help"}) if i < 14 else ("Pine Example", "London, UK", {})
    Run.jobs[f"as/x/far{i}"] = {**Run.jobs["as/x/1"], "id": f"far{i}", "t": f"Backend Engineer abroad {i}", "c": firm, "w": "AB", "where": city, "u": f"https://example.com/far{i}", "v": "good fit", "why": [], "first": ago(48), "ai": None, **more}
for i in range(3):                                               # worldwide: a sponsor and an ad with help
    firm, city, more = ("Pine Example", "Austin, TX", {}) if i < 2 else ("Elm Example", "Singapore", {"visa": "help"})
    Run.jobs[f"as/x/world{i}"] = {**Run.jobs["as/x/1"], "id": f"world{i}", "t": f"Backend Engineer worldwide {i}", "c": firm, "w": "WW", "where": city, "u": f"https://example.com/world{i}", "v": "good fit", "why": [], "first": ago(48), "ai": None, **more}
page.sponsors = lambda: {"UK": {"pineexample"}, "US": {"pineexample"}}
rows, far = page.shown(Run()), page.shown(Run(), "AB")
(out / "abroad.page").write_bytes(v.page_seal(page.abroad(Run(), page.few(far), len(far)).encode(), page.BLOCK))
far = page.shown(Run(), "WW")
(out / "world.page").write_bytes(v.page_seal(page.abroad(Run(), page.few(far), len(far)).encode(), page.BLOCK))
text = page.text(Run(), ["Sales Engineer · Acorn Example · Germany"], ["gh/acme: error 404 since 2026-12-20, may have moved"], rows)
(out / "companies.page").write_bytes(v.page_seal(page.companies(Run(), rows, ["Hazel Example"]).encode(), page.BLOCK))
(out / "more.page").write_bytes(v.page_seal(page.more(Run(), rows).encode(), page.BLOCK))
Run.jobs = {f"fh/in-data/{i}": {**Run.jobs["fh/in-data/1"], "id": str(i), "t": f"Data Engineer in doubt {i}", "seen": ago(24 * (9 if i > 1 else 3))[:10]} for i in (1, 2, 3)}
(out / "doubt.page").write_bytes(v.page_seal(page.more(Run(), page.shown(Run())).encode(), page.BLOCK))
(out / "list.page").write_bytes(v.page_seal(text.encode(), page.BLOCK))
old = json.loads(text)                                           # the list as it was before December 23, 2026: the page must open it too
for j in old["jobs"]:
    for name in ("known", "missing", "like", "applied", "more", "risen", "open", "second", "cv", "visa"):
        del j[name]
(out / "old.page").write_bytes(v.page_seal(json.dumps(old).encode(), page.BLOCK))
(out / "silent.page").write_bytes(v.page_seal(json.dumps({**json.loads(text), "ai_silent": True}).encode(), page.BLOCK))
(out / "run.json").write_text(json.dumps({"last": stamp()}))
