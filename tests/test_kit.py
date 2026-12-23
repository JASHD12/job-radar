"""A kit whose applications name their ads: which ads count, what is "applied", which words and which ready CV stand on a card."""
import types
import pytest, yaml
from made_up_kit import make
from radar import core, kit, page, run
from test_match import OWN
from test_all import AD


@pytest.fixture(scope="module")
def linked(tmp_path_factory):
    return core.read_kit(make(tmp_path_factory.mktemp("linked"), linked=True))


def runner(p):
    me = types.SimpleNamespace(st=types.SimpleNamespace(read=lambda _: core.save(p)))
    run.Run.load_profile(me)
    return me


def test_only_the_ads_of_applications_count(linked):
    p = core.profile(linked)
    assert len(linked["ads"]) == 60 and len(core.own_ads(linked)) == p["n"] == len(p["ads"]) == 40 and p["df"]["Jenkins"] == 0
    assert len(p["applied"]) == len(p["sent"]) == 40 and ("Any", "AI Engineer") not in p["applied"]                  # ready CVs and templates are no applications
    without = {**linked, "content": {n: raw.replace(b"  ad: ", b"  file: ") for n, raw in linked["content"].items()}}
    few = {**linked, "content": {n: raw for n, raw in linked["content"].items() if not n.startswith("example_") or int(n[8:-5]) < 29}}
    for old in (without, few):                                   # a kit that does not name its ads, or only a few: all count, as before
        q = core.profile(old)
        assert q["n"] == 60 and q["df"]["Jenkins"] == 20


def test_reduced_kit_keeps_the_links_and_no_file_names(linked):
    small = core.slim(linked)
    files, p = core.files(small), core.profile(linked)
    assert core.profile(core.read_kit(kit.io.BytesIO(kit.pack(linked)))) == {**p, "part": core.profile(small)["part"]}
    assert len(small["ads"]) == 40 and not [n for n in files if "madeupname" in n or "example_0.yaml" in n] and core.load(core.save(p), part=True) == {**p, "applied": [tuple(x) for x in p["applied"]]}
    old = core.json.loads(core.save(p))                          # a profile made before these fields existed can still be read
    for name in ("names", "cvs", "sent"):
        del old[name]
    q = core.load(core.json.dumps(old), part=True)
    assert q["names"] == q["cvs"] == {} and runner(q).sent[0] == ("example0", set(), None)


def test_applied(linked):
    ads = {**linked["ads"], "jobs_example_0.txt": "Backend Engineer | Example 0 GmbH\n" + OWN("red"), "jobs_example_1.txt": OWN("blue"), "jobs_example_50.txt": OWN("market")}
    me, long = runner(core.profile({**linked, "ads": ads})), "Platform Engineer for Search and Ranking Systems"
    me.sent.append(("oakexample", {core.same_job("", "", long)[2]}, None))
    done = lambda company, title, text: run.Run.done(me, {"c": company, "t": title}, text)
    assert done("Example 0 GmbH", "Backend Engineer", OWN("red")) and done("Example 0", "Software Engineer (m/w/d)", OWN("red") + " One more sentence at the end.")
    assert not done("Example 0 GmbH", "Backend Engineer", OWN("green"))                                             # the same company and a common title are no proof
    assert not done("Example 0 GmbH", "Backend Engineer", OWN("blue").partition("blue0")[0] + OWN("other"))
    assert done("Another name of it", "Backend Engineer", OWN("red"))                                              # nearly the same text: the company name in the kit was another one
    assert not done("Example 50 GmbH", "Backend Engineer", OWN("market"))                                          # only a sample of the market
    assert done("Oak Example GmbH", long + " (m/w/d)", OWN("green")) and not done("Elm Example", long, OWN("green"))                  # a long title at the same company is proof enough
    old = runner({**core.profile({**linked, "ads": ads}), "sent": [["Example 0 GmbH", [], None]]})                  # a profile from before: any saved ad counts, but only at a company with an application
    assert run.Run.done(old, {"c": "Example 0", "t": "x"}, OWN("blue")) and not run.Run.done(old, {"c": "Another name", "t": "x"}, OWN("blue"))


def test_places_of_a_newer_program_are_left_out(linked):
    st = types.SimpleNamespace(names=lambda _: ["jobs/a.page"], read=lambda _: core.save(core.profile(linked)), read_json=lambda name, default: {"gh/a/1": {"w": "DE"}, "gh/a/2": {"w": "XX"}} if name == "jobs/a.page" else default)
    assert list(run.Run(st, {}, []).jobs) == ["gh/a/1"]


def test_the_card_names_what_the_ad_says(linked):
    bank = {**yaml.safe_load(linked["skills_bank.yaml"]), "Acorn Desk": {"aliases": ["friendly atmosphere"], "companies": ["acorn"]}}         # the kit's own word for something general
    me = runner(core.profile({**linked, "skills_bank.yaml": yaml.safe_dump(bank).encode()}))
    me.done, me.rise = lambda *_: False, lambda _: False
    rec = {"t": "Backend Engineer", "c": "Oak Example", "w": "DE", "s": "gh", "b": "oak", "id": "1", "first": page.stamp()}
    run.Run.record(me, rec, core.clean(AD + "\n<li>A friendly atmosphere</li>\n<li>Experience with COBOL</li>"))
    assert "Acorn Desk" in rec["has"] and "Acorn Desk" not in rec["own"] and {"Python", "Kubernetes", "Kafka"} <= set(rec["own"]) and rec["miss"] == ["COBOL"] and rec["said"] == len(rec["has"]) - 1
    run.Run.record(me, rec, core.clean("We build software for you. " * 60 + "A friendly atmosphere"))
    assert rec["own"] == ["Acorn Desk"] and rec["said"] == 1                                                            # better than an empty line
    assert core.found({**me.p, "own": {("make",): "Make"}, "gap": {}}, "This makes sense")[0] == set()                # a plural of a plain English word is no skill


@pytest.mark.parametrize("title, place, want", [
    ("Backend Engineer (m/w/d)", "DE", "Software Engineer"), ("Senior AI Engineer", "IN", "AI Engineer"), ("KI-Entwickler", "DE", "AI Engineer"), ("LLM Platform Engineer", "EU", "AI Engineer"),
    ("QA Automation Engineer - Payments", "DE", "QA Automation Engineer"),                                         # a role that this program does not know: its name stands in the title
    ("Data Scientist", "DE", "Software Engineer"), ("Machine Learning Engineer", "DE", "Software Engineer")])       # no ready CV for these: the general one
def test_ready_cv(linked, title, place, want):
    p = core.profile(linked)
    cvs = p["cvs"][page.letter.MARKET[place]]
    assert cvs[page.cv(p, {"t": title, "w": place})] == want
    assert page.cv({**p, "cvs": {}}, {"t": title, "w": place}) is None                                              # a kit without ready CVs
    more = {**p, "cvs": {m: {"ds": "Data Scientist", "ml": "Machine Learning Engineer", **x} for m, x in p["cvs"].items()}}
    assert more["cvs"]["india"][page.cv(more, {"t": title, "w": "IN"})] == (title if title in ("Data Scientist", "Machine Learning Engineer") else want)
