"""AI check: which jobs get an answer, when it is asked again, what happens when Claude is silent."""
import types
from radar import ai, core
from test_all import folder, ready, world
from test_match import kit_with


def asked(w):
    """Titles of all ads that Claude was asked about since the last question."""
    f = w.top / "asked.txt"
    out = f.read_text().split("\n")[:-1] if f.exists() else []
    new, w.old = out[getattr(w, "old", 0):], len(out)
    return sorted(new)


def test_jobs_on_the_page_get_one_answer(world, tmp_path):
    w = world
    w.post("acme", 20, "Data Engineer")
    w.post("acme", 21, "Data Engineer", where="Munich, Germany")
    ready(w)                                                     # until now without a key
    w.radar(ai="possible")
    assert asked(w) == ["Backend Engineer", "Data Engineer"]     # not the second city, and not the title rules' long shots
    assert all(j["ai"]["fit"] == "possible" for j in w.page()["jobs"])
    w.radar(ai="possible")
    assert asked(w) == []
    w.radar("kit", "send", str(kit_with(w, tmp_path / "new", [("Example 9 GmbH", "Cloud Engineer")])))
    assert "kit: accepted" in w.radar(ai="possible") and asked(w) == []        # one more application costs nothing
    w.post("acme", 22, "Data Engineer", where="Hamburg, Germany")
    w.radar(ai="possible")
    assert asked(w) == [] and all(j["ai"] for j in w.page()["jobs"])           # a new city of a known job


def test_ai_is_silent(world):
    w = world
    ready(w)
    w.radar(ai="none")
    assert asked(w) == ["Backend Engineer"] and not w.page()["ai_silent"]
    for _ in range(4):
        w.radar(ai="none")
    assert len(asked(w)) == 2                                    # each wait is longer than the last one
    w.radar(ai="none", minutes=200)
    assert w.page()["ai_silent"] and [j["title"] for j in w.page()["jobs"]] == ["Backend Engineer"]
    w.radar(ai="strong", minutes=200)
    assert not w.page()["ai_silent"] and w.page()["jobs"][0]["ai"]["fit"] == "strong"


def test_ai_knows_the_years_of_a_skill(folder):
    p = core.profile(core.read_kit(folder))
    text = ai.person(p)
    assert p["since"]["Python"] == 2.67 and "Python (2.5 years)" in text and "Kafka (" in text        # two of three jobs, without the internship
    assert "Rust" in text and "Rust (" not in text and "Applies to jobs like: backend engineer, data engineer, machine learning engineer\n" in text + "\n"
    assert not any(x in text for x in ("Acorn", "Example 0", "Robin"))
    answer = ai.Answer(fit="strong", summary="x", reasons=[ai.Reason(skill="Python (2.5 years)", quote="Experience with Python")], gaps=[])
    assert ai.checked(answer, p, "Experience with Python is needed")["reasons"] == [("Python", "Experience with Python")]


def test_what_makes_an_answer_old(folder):
    p = core.profile(core.read_kit(folder))
    kafka, java = {"has": ["Kafka", "Python"], "miss": ["Scala"]}, {"has": ["Java"], "miss": []}
    same = lambda q, rec: ai.basis(p, rec) == ai.basis(q, rec)
    new = {**p, "proof": {**p["proof"], "Kafka": 0.45}}
    assert not same(new, kafka) and same(new, java)
    assert same({**p, "applied": [("X", "Cloud Engineer")]}, kafka) and same({**p, "years": p["years"] + 0.05}, java)
    assert not same({**p, "german": "b2"}, java) and not same({**p, "since": {**p["since"], "Java": 9}}, java)


def test_ai_answer_that_cannot_be_used(folder):
    p = core.profile(core.read_kit(folder))
    client = lambda **k: types.SimpleNamespace(messages=types.SimpleNamespace(parse=lambda **_: types.SimpleNamespace(**k)))
    assert ai.ask(client(stop_reason="refusal", parsed_output=None), "m", p, "t", "x") is False
    assert ai.ask(types.SimpleNamespace(messages=types.SimpleNamespace(parse=lambda **_: 1 / None)), "m", p, "t", "x") is None
