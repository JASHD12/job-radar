"""Every reader of sites.py with a made-up answer. No network."""
import io, json, threading, time, types
import pytest
from radar import core, page, run, sites, sources, state
from test_all import AD, folder

DAY = lambda n: sites.before(n)


@pytest.fixture
def web(monkeypatch):
    """answer(url, body) -> what the site sends. Notes every call."""
    calls = []

    def use(answer):
        def call(system, url, etag=None, body=None, raw=False):
            calls.append(url)
            return answer(url, body), None
        monkeypatch.setattr(sources, "call", call)
        return calls
    return use


def read(system, token, known=(), etags=None, group="all", home="-"):
    jobs, tags, whole = sources.listing(sources.Board(system, token, "X", group, home), etags or {}, known)
    return jobs, tags, whole


def spot(j, home="-"):
    return core.place(j.where, j.country, home)


def test_personio(web, folder):
    position = lambda i, name, text, **more: f"<position><id>{i}</id><office>{more.get('office', 'Berlin')}</office><additionalOffices><office>München</office></additionalOffices><name>{name}</name><jobDescriptions>" + (
        f"<jobDescription><name>Your profile</name><value><![CDATA[<li>{text}</li>]]></value></jobDescription>" if text else "") + f"</jobDescriptions><employmentType>{more.get('kind', 'permanent')}</employmentType><schedule>{more.get('hours', 'full-time')}</schedule><createdAt>2026-12-20T10:00:00+00:00</createdAt></position>"
    files = {"en": position(1, "Backend Engineer", "3+ years of Python") + position(2, "Entwickler", "") + position(3, "Backend Engineer", "x", kind="working_student") + position(4, "Backend Engineer", "x", hours="part-time"),
             "de": position(1, "Backend Entwickler", "3+ Jahre Python") + position(2, "Softwareentwickler", "Du kannst Python")}
    web(lambda url, _: f"<workzag-jobs>{files[url[-2:]]}</workzag-jobs>".encode())
    jobs, tags, whole = read("pe", "acorn")
    a, b, student, part = jobs
    assert whole and tags == {"no tag": ""} and spot(a) == "DE" and a.date == "2026-12-20" and (a.title, a.url) == ("Backend Engineer", "https://acorn.jobs.personio.de/job/1?language=en")
    assert "Your profile\n" in sources.full_text(a) and "3+ years of Python" in sources.full_text(a) and "München" in a.where
    assert b.title == "Softwareentwickler" and b.url.endswith("language=de") and "Du kannst Python" in b.text        # exists only in German
    r = sources.read_board(core.profile(core.read_kit(folder)), sources.Board("pe", "acorn", "Acorn", "all", "DE"), {}, set())
    assert {j.id: why for j, _, _, _, why, _ in r.new} == {"1": None, "2": None, "3": "contract", "4": "contract"}


def test_feeds(web):
    item = lambda title, place, i: f"<item><title>{title} ({place})</title><description>&lt;p&gt;Wir bauen &amp;amp; testen&lt;/p&gt;</description><link>https://example.com/{i}</link><g:id>{i}</g:id><g:location>{place}</g:location></item>"
    files = {
        sites.FEEDS["bmw"]: '<rss xmlns:g="http://base.google.com/ns/1.0"><channel><title>x</title>' + item("Software Engineer (w/m/x)", "München, BY, DE, 80809", 1) + item("Engineer", "Indianapolis, IN, US, 46201", 2) + item("Engineer", "Pune, MH, IN", 3) + item("Engineer", "Oldenburg", 4) + "</channel></rss>",
        sites.FEEDS["google"]: "<jobs><job><jobid>7</jobid><title>Software Engineer, T&amp;amp;I</title><url>https://example.com/7</url><published>2026-12-04T16:37:55.733Z</published><jobtype>FULL_TIME</jobtype><description>&lt;h3&gt;Minimum qualifications:&lt;/h3&gt;</description>"
                               "<locations><location><city>Warsaw</city><country>Poland</country></location><location><city>Munich</city><country>Germany</country></location></locations></job></jobs>",
        sites.FEEDS["servicenow"]: "<source><job><title><![CDATA[Engineer]]></title><date>Tue, 22 Dec 2026 18:54:13 GMT</date><requisitionid>JBR1</requisitionid><url>https://example.com/8</url><city>Hyderabad</city><country>India</country><description>x</description></job></source>",
        sites.FEEDS["iqm"]: '<rss xmlns:tt="https://teamtailor.com/locations"><channel><item><title>Engineer</title><description>x</description><pubDate>Thu, 03 Dec 2026 11:29:59 +0200</pubDate><link>https://example.com/9</link><guid isPermaLink="false">9-a</guid>'
                            "<tt:locations><tt:location><tt:name>HQ</tt:name><tt:city>Munich</tt:city><tt:country>Germany</tt:country></tt:location></tt:locations></item></channel></rss>"}
    web(lambda url, _: files[url].encode())
    a, usa, b, c = read("xf", "bmw")[0]                          # a town in Indiana is not India
    assert spot(usa) == "WW"
    assert [(j.id, spot(j)) for j in (a, b, c)] == [("1", "DE"), ("3", "IN"), ("4", "DE")] and a.title == "Software Engineer (w/m/x)" and "Wir bauen & testen" in sources.full_text(a)
    g, = read("xf", "google")[0]
    assert (g.title, g.date, spot(g), g.id) == ("Software Engineer, T&I", "2026-12-04", "DE", "7") and core.musts(sources.full_text(g) + "\n5+ years") is not None
    s, = read("xf", "servicenow")[0]
    t, = read("xf", "iqm")[0]
    assert (s.id, s.date, spot(s)) == ("JBR1", "2026-12-22", "IN") and (t.id, t.date, spot(t)) == ("9-a", "2026-12-03", "DE")


def test_small_systems(web):
    answers = {
        "recruitee": {"offers": [{"id": 5, "title": "Engineer", "description": "<p>We</p>", "requirements": "<li>Python</li>", "careers_url": "https://example.com/5", "created_at": "2026-12-01 10:00:00 UTC", "locations": [{"city": "Karlsruhe", "country_code": "DE"}], "employment_type_code": "fulltime_permanent"}]},
        "workable": {"jobs": [{"shortcode": "AB1", "title": "Engineer", "url": "https://example.com/6", "published_on": "2026-12-02", "description": "x", "city": "Munich", "country": "Germany", "employment_type": "Full-time"}]},
        "lever": [{"id": "u-1", "text": "Engineer", "hostedUrl": "https://example.com/7", "createdAt": 1797897600000, "categories": {"location": "Berlin"}, "description": "x"}]}
    web(lambda url, _: next(v for k, v in answers.items() if k in url))
    for system, i, date in ("rc", "5", "2026-12-01"), ("wk", "AB1", "2026-12-02"), ("le", "u-1", "2026-12-22"):
        j, = read(system, "x")[0]
        assert (j.system, j.id, j.date, spot(j)) == (system, i, date, "DE") and j.text
    offer = answers["recruitee"]["offers"][0]
    assert read("rc", "acorn")[0][0].url == "https://example.com/5"
    offer["slug"] = "engineer-5"
    assert read("rc", "acorn")[0][0].url == "https://acorn.recruitee.com/o/engineer-5"               # not the company's own site
    offer["careers_url"] = "https://birch.recruitee.com/o/x"
    assert read("rc", "acorn")[0][0].url == "https://birch.recruitee.com/o/x"


def test_amazon(web):
    row = lambda i, land: {"id_icims": i, "title": "Software Engineer", "job_path": f"/en/jobs/{i}", "posted_date": "December  2, 2026", "city": "Berlin", "country_code": land, "description": "We", "basic_qualifications": "- 3+ years<br/>- Python", "preferred_qualifications": "Kafka",
                           "is_intern": i == 11, "locations": [json.dumps({"city": c, "normalizedCountryCode": l}) for c, l in (("Seattle", "USA"), ("Berlin", "DEU"))] if i == 10 else []}
    calls = web(lambda url, _: {"hits": 2, "jobs": [row(10, "DEU"), row(11, "DEU")]} if "DEU" in url else {"hits": 1, "jobs": [{**row(12, "GBR"), "city": "London", "locations": [json.dumps({"city": "London", "normalizedCountryCode": "GBR"})]}]} if "GBR" in url else {"hits": 0, "jobs": []})
    (a, b, c), tags, whole = read("am", "amazon")
    assert len(calls) == 3 and "country_code[]=GBR" in calls[-1] and (c.where, spot(c)) == ("London, United Kingdom", "AB")
    assert whole and a.where.startswith("Berlin, Germany ; ") and spot(a) == "DE" and a.date == "2026-12-02" and a.url == "https://www.amazon.jobs/en/jobs/10" and b.kind == "intern"
    assert "Basic qualifications\n- 3+ years" in sources.full_text(a) and "3+ years" in core.musts(sources.full_text(a)) and "Kafka" not in core.musts(sources.full_text(a))


def test_oracle(web):
    row = lambda i, land: {"Id": str(i), "Title": "Engineer", "PostedDate": "2026-12-01", "PrimaryLocation": {"IN": "Bengaluru, India", "NL": "Amsterdam, Netherlands"}[land], "PrimaryLocationCountry": land, "secondaryLocations": []}

    def answer(url, _):
        if "Details" in url:
            return {"items": [{"ExternalDescriptionStr": "<p>We</p>", "ExternalQualificationsStr": "<li>Java</li>"}]}
        if "facetsList" in url:
            return {"items": [{"locationsFacet": [{"Name": "India", "Id": 77}, {"Name": "Japan", "Id": 78}] if "oraclecloud.com/hcmRestApi" in url and "eeho" in url else []}]}
        start = int(url.partition("offset=")[2].partition(",")[0])
        return {"items": [{"TotalJobsCount": 250, "requisitionList": [row(i, "IN" if "Facet=77" in url or i % 2 else "NL") for i in range(start, min(250, start + 200))]}]}
    calls = web(answer)
    jobs, _, whole = read("or", "oracle")
    assert whole and len(jobs) == 250 and {spot(j) for j in jobs} == {"IN"} and "Facet=77" in calls[-1]
    assert "Qualifications" in sources.full_text(jobs[0]) and "Java" in sources.full_text(jobs[0])
    assert [spot(j) for j in read("or", "uber")[0][:2]] == ["AB", "IN"] and "LocationsFacet" not in calls[-1]


def test_eightfold(web):
    row = lambda i: {"id": i, "name": "Engineer", "locations": ["Bangalore BTP (India)"], "standardizedLocations": ["Bengaluru, KA, IN"], "postedTs": 1797897600 - i * 86400}
    web(lambda url, _: {"data": {"jobDescription": "<p>Java</p>"}} if "details" in url else {"data": {"count": 25, "positions": [row(i) for i in range(int(url.partition("start=")[2].partition("&")[0]), 25)][:10]}})
    jobs, _, whole = read("ef", "infineon-in")
    assert whole and len(jobs) == 25 and spot(jobs[0]) == "IN" and jobs[0].date == "2026-12-22" and "Java" in sources.full_text(jobs[0])


def test_workday(web):
    posting = lambda i, land: {"title": "Engineer", "externalPath": f"/job/{land}/Engineer_JR{land}{i}", "locationsText": "2 Locations" if i else "Berlin", "postedOn": ["Posted Today", "Posted Yesterday", "Posted 5 Days Ago", "Posted 30+ Days Ago"][min(i, 3)]}
    asked = []

    def answer(url, body):
        if body is None:
            return {"jobPostingInfo": {"jobDescription": "<p>Java</p>"}}
        asked.append(body["appliedFacets"])
        if not body["appliedFacets"]:
            return {"total": 2000, "jobPostings": [], "facets": [{"facetParameter": "main", "values": [{"facetParameter": "land", "descriptor": "Country", "values": [{"descriptor": "Germany", "id": "g"}, {"descriptor": "India", "id": "i"}]}]}]}
        land, start = body["appliedFacets"]["land"][0], body["offset"]
        n = {"g": 45, "i": 1}[land]
        return {"total": 0 if start else n, "jobPostings": [posting(i, land) for i in range(start, min(n, start + 20))] or [{"bulletFields": ["x"]}]}
    calls = web(answer)
    jobs, _, whole = read("wd", "expedia")
    assert whole and len(jobs) == 46 and [j.date for j in jobs[:4]] == [DAY(0), DAY(1), DAY(5), DAY(31)] and {spot(j) for j in jobs[:45]} == {"DE"} and jobs[1].where == "Germany (2 Locations)" and spot(jobs[45]) == "DE"
    assert "Java" in sources.full_text(jobs[0]) and calls[-1] == "https://expedia.wd108.myworkdayjobs.com/wday/cxs/expedia/search/job/g/Engineer_JRg0"
    old, cities = answer, {"facets": [{"facetParameter": "jobFamily", "values": [{"descriptor": "India", "id": "z"}]}, {"facetParameter": "locations", "values": [{"descriptor": x, "id": x} for x in ("Pune", "Oslo", "IN KA BANGALORE Office", "(USA) MD BERLIN 1 STORE")]}]}
    asked.clear()
    web(lambda url, body: cities if body and not body["appliedFacets"] else asked.append(body["appliedFacets"]) or {"total": 0, "jobPostings": []})
    assert read("wd", "expedia")[0] == [] and asked == [{"locations": ["Pune", "IN KA BANGALORE Office"]}]          # only cities, and none in Germany
    web(old)
    assert not read("wd", "expedia", known={"JRg19"}, etags={"no tag": ""})[2]                                    # stops at a known job


def test_apple(web):
    row = lambda i: {"id": i, "postingTitle": "Engineer", "postDateInGMT": "2026-12-21T00:00:00Z", "transformedPostingTitle": "engineer", "locations": [{"name": "Munich", "countryName": "Germany"}]}
    detail = json.dumps(json.dumps({"loaderData": {"jobDetails": {"jobsData": {"jobSummary": "We \u201cbuild\u201d", "description": "You", "minimumQualifications": "Swift", "preferredQualifications": "Metal"}}}}))

    def answer(url, body):
        if body is None:
            return f"<script>window.__staticRouterHydrationData = JSON.parse({detail});</script>".encode()
        de = body["filters"]["locations"] == ["postLocation-DEUC"]
        return {"res": {"totalRecords": 2 if de else 0, "searchResults": [row("200-1"), row("PIPE-2")] if de else []}}
    web(answer)
    (j,), _, whole = read("ap", "apple")
    text = sources.full_text(j)
    assert whole and (j.id, spot(j), j.url) == ("200-1", "DE", "https://jobs.apple.com/en-in/details/200-1/engineer") and "“build”" in text and "Swift" in core.musts(text) and "Metal" not in core.musts(text)


def test_pages_stop_at_the_right_place():
    J = lambda i, date: sources.Job("wd", "x", str(i), "", "", "", "", date, "", None)
    rows = [J(i, DAY(i // 10)) for i in range(100)]
    get = lambda start: (rows[start:start + 20], len(rows[start:start + 20]), 100)
    turn = lambda known, stop=float("inf"): [len(x) if isinstance(x, list) else x for x in sites.turn(get, known, stop)]
    assert turn(()) == [100, True] and turn({"19"}) == [20, False] and turn({"zzz"}) == [60, False]              # nothing known: stops where the jobs are older than three days
    with pytest.raises(sites.Cut):
        turn((), time.time() - 1)


def test_a_long_list_gets_further_every_time(web, folder, monkeypatch):
    """Ten seconds a call, 100 seconds a search: the pages may take half of it, then come the texts."""
    clock = [1000.0]
    monkeypatch.setattr(sites.time, "time", lambda: clock[0])
    row = lambda i: {"id": i, "name": "Backend Engineer", "locations": ["Pune, India"], "standardizedLocations": ["Pune, MH, IN"], "postedTs": 1797897600}

    def answer(url, _):
        clock[0] += 10
        return {"data": {"jobDescription": "Java"}} if "details" in url else {"data": {"count": 200, "positions": [row(i) for i in range(int(url.partition("start=")[2].partition("&")[0]), 200)][:10]}}
    web(answer)
    p, seen = core.profile(core.read_kit(folder)), set()
    for turn in 1, 2, 3:
        r = sources.read_board(p, sources.Board("ef", "infineon-in", "X", "all", "-"), {}, seen, stop=clock[0] + 100)
        assert (r.state, r.complete) == ("ok", False) and 3 <= len(r.new) <= 6 and r.late
        seen |= {j.id for j, *_ in r.new}
    assert len(seen) >= 9


def test_a_few_missing_texts_do_not_load_all_pages_again(web, folder):
    """The next search begins at the first page again: after a refusal or for a few texts it must not come at once."""
    row = lambda i: {"id": i, "name": "Backend Engineer", "locations": ["Pune, India"], "standardizedLocations": ["Pune, MH, IN"], "postedTs": 1797897600}
    asked = []

    def answer(url, _):
        if "details" not in url:
            return {"data": {"count": 5, "positions": [row(i) for i in range(5)]}}
        asked.append(url)
        if len(asked) > 2:
            raise sources.Paused
        return {"data": {"jobDescription": "Java"}}
    web(answer)
    r = sources.read_board(core.profile(core.read_kit(folder)), sources.Board("ef", "infineon-in", "X", "all", "-"), {}, set())
    assert (r.state, r.refused, len(r.new), len(r.late)) == ("ok", True, 2, 3)

    class Memory:
        seen, save_seen = staticmethod(lambda *_: {}), staticmethod(lambda *_: None)

    def minutes(name, late, refused):
        me, x = types.SimpleNamespace(boards={}, st=Memory(), status={}, jobs={}, cfg={"due_minutes": {"am": 30, "ef": 60, "gh": 15}, "keep_days": {"ids_of_closed_jobs": 60}}), sources.Reading(None)
        x.late, x.refused = set(range(late)), refused
        run.Run.absorb(me, name, False, x)
        at = me.boards[name]["next"]
        return at and round(-60 * state.age(at))
    assert [minutes(*x) for x in (("ef/a", 0, False), ("ef/a", 1, False), ("ef/a", 40, False), ("ef/a", 40, True), ("am/a", 40, True), ("am/a", 1, False), ("gh/a", 1, False))] == [60, 60, "", 60, 60, 30, ""]


def test_no_time_left_is_no_error(web, folder):
    web(lambda url, _: {"hits": 0, "jobs": []})
    r = sources.read_board(core.profile(core.read_kit(folder)), sources.Board("am", "amazon", "Amazon", "all", "-"), {}, set(), stop=0)
    assert (r.state, r.error) == ("cut", "")


def test_robots(monkeypatch):
    texts = {"https://a.example/robots.txt": b"User-agent: *\nDisallow: /jobs/results?page=\nDisallow: /private/*.xml$\nAllow: /private/open.xml\n\nUser-agent: other\nDisallow: /\n", "https://b.example/robots.txt": b"User-agent: x\nUser-agent: *\nDisallow: /"}
    monkeypatch.setattr(sources, "call", lambda system, url, etag=None, body=None, raw=False: (texts[url], None))
    monkeypatch.setattr(sites, "_rules", {})
    assert [sites.allowed("https://a.example" + x) for x in ("/jobs", "/jobs/results?page=2", "/private/a.xml", "/private/a.xml?x=1", "/private/open.xml")] == [True, False, False, True, True]
    assert not sites.allowed("https://b.example/jobs")
    monkeypatch.undo()
    monkeypatch.setattr(sources, "strict", lambda url: False)
    with pytest.raises(sources.Refused):
        sources.call("xf", "https://a.example/feed.xml")


def test_doctor_asks_every_robots_txt(monkeypatch):
    """Official APIs too, also when the last search read the board: one of them refused, and nobody noticed."""
    robots = {"boards-api.greenhouse.io": b"User-agent: *\nDisallow: /embed/", "api.lever.co": b"User-agent: FriendlyBot\nAllow: /v0/\nUser-agent: *\nDisallow: /", "api.ashbyhq.com": 401, "apply.workable.com": 403}
    asked, files = [], {}

    class Answer(io.BytesIO):
        headers = {}

    def urlopen(ask, timeout):
        asked.append(ask.full_url)
        host, _, path = ask.full_url.removeprefix("https://").partition("/")
        answer = robots[host] if path == "robots.txt" else b'{"jobs": []}'
        threading.Event().wait(0.02)                             # long enough for the other boards to come too
        if isinstance(answer, int):
            raise sources.urllib.error.HTTPError(ask.full_url, answer, "", {}, None)
        return Answer(answer)
    monkeypatch.setattr(sources.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(sources.time, "sleep", lambda s: None)
    monkeypatch.setattr(sources, "strict", None)                 # doctor() sets it
    monkeypatch.setattr(sites, "_rules", {})
    read = {"next": state.stamp(state.now() + run.datetime.timedelta(minutes=9))}
    st = types.SimpleNamespace(read_json=lambda *_: {f"{s}/{b}": read for s in ("gh", "lv") for b in "abcdefgh"}, write=files.__setitem__, push=lambda *_: None)
    run.doctor(st, [sources.Board(s, b, "", "all", "-") for s, tokens in (("gh", "abcdefgh"), ("as", "a"), ("lv", "abcdefgh"), ("wk", "a")) for b in tokens])
    rows = {(x[0], x[2].strip(), x[4]) for x in (row.split("\t") for row in files["doctor.tsv"].splitlines())}
    assert rows == {("gh", "ok", "the last search read it"), ("as", "ok", ""), ("lv", "Refused", ""), ("wk", "Refused", "")}                 # 401 at Ashby says nothing, 403 elsewhere is a refusal
    assert sorted(asked) == sorted([f"https://{host}/robots.txt" for host in robots] + ["https://api.ashbyhq.com/posting-api/job-board/a"])   # every file once, and no list that is closed or just read


def test_second_link():
    job = {"s": "gh", "b": "acorn", "id": "12", "u": "https://acorn.example/jobs/12"}
    assert page.second(job) == "https://job-boards.greenhouse.io/embed/job_app?for=acorn&token=12"
    assert page.second({**job, "u": "https://job-boards.eu.greenhouse.io/acorn/jobs/12"}) == page.second({**job, "s": "as"}) == ""


def test_workday_counts_per_cluster(monkeypatch):
    asked = []

    def urlopen(ask, timeout):
        asked.append(ask.full_url)
        raise sources.urllib.error.HTTPError(ask.full_url, 429 if ".wd5." in ask.full_url else 404, "", {}, None)
    monkeypatch.setattr(sources.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(sources.time, "sleep", lambda s: None)
    monkeypatch.setattr(sources, "paused", {})
    for host, error in (("a.wd5", sources.Paused), ("b.wd5", sources.Paused), ("c.wd3", sources.urllib.error.HTTPError)):
        with pytest.raises(error):
            sources.call("wd", f"https://{host}.myworkdayjobs.com/x", body={"limit": 20})
    assert len(asked) == 2 and list(sources.paused) == ["wd5.myworkdayjobs.com"]                                 # b was not asked any more
    assert [sites.line(*x) for x in (("wd", "expedia"), ("wd", "postman"), ("wd", "salesforce"), ("gh", "x"))] == ["wd wd108", "wd wd108", "wd wd12", "gh"]


def test_arbeitnow(web, folder):
    now = int(time.time())
    row = lambda n, title, where="Berlin", company="Acorn GmbH", text=AD: {"slug": f"a-long-name-{n}", "title": title, "company_name": company, "location": where, "remote": False, "url": f"https://www.arbeitnow.com/jobs/{n}",
                                                                          "description": text, "job_types": [], "created_at": now - n}
    pages = {"1": [row(1, "Backend Engineer"), row(2, "Backend Engineer", company="Jobgether"), row(3, "Backend Engineer", "Wien"), row(4, "Koch")], "2": [row(5, "Data Engineer"), row(6, "Fahrer")]}
    calls = web(lambda url, _: {"data": pages[url[-1]], "links": {"next": "x" if url[-1] == "1" else None}})
    p, board = core.profile(core.read_kit(folder)), sources.Board("an", "arbeitnow", "", "europe", "-")
    r = sources.read_board(p, board, {}, set())
    assert [(spot, title, firm) for _, spot, title, firm, *_ in r.new] == [("DE", "Backend Engineer", "Acorn GmbH"), ("DE", "Data Engineer", "Acorn GmbH")] and "Python" in r.new[0][5]
    assert len(calls) == 2 and not r.complete and len(r.ids) == 5 and len(r.outside) == 3            # other places and other kinds of jobs are only noted as seen
    calls.clear()
    pages["1"].insert(0, row(0, "Cloud Engineer"))
    r = sources.read_board(p, board, {"no tag": ""}, r.ids)
    assert [title for _, _, title, *_ in r.new] == ["Cloud Engineer"] and len(calls) == 1             # all others are known: no second page

    def refuse(url, _):
        if int(url[-1]) > limit:
            raise sources.Paused
        return {"data": pages[url[-1]], "links": {"next": "x"}}
    web(refuse)
    limit = 1
    r = sources.read_board(p, board, {}, set())
    assert r.state == "ok" and [title for _, _, title, *_ in r.new] == ["Cloud Engineer", "Backend Engineer"] and not r.complete     # refused at the second page: the first one stays
    limit = 0
    assert sources.read_board(p, board, {}, set()).error == "429"


def test_ids_of_a_job_board_are_forgotten_soon():
    day = lambda n: str((state.now() - run.datetime.timedelta(days=n)).date())
    kept = {}
    for name in ("an/a", "gh/a"):
        st = types.SimpleNamespace(seen=lambda *_: {"new": [day(3), ""], "old": [day(20), ""]}, save_seen=lambda s, b, seen: kept.update({s: set(seen)}))
        me, x = types.SimpleNamespace(boards={}, st=st, status={}, jobs={}, cfg={"due_minutes": {"an": 60, "gh": 15}, "keep_days": {"ids_of_closed_jobs": 60}}), sources.Reading(None)
        run.Run.absorb(me, name, False, x)
    assert kept == {"an": {"new"}, "gh": {"new", "old"}}


def test_the_company_knows_its_jobs_better_than_a_job_board(folder):
    p, days = core.profile(core.read_kit(folder)), lambda n: state.stamp(state.now() - run.datetime.timedelta(days=n))
    job = {"t": "Backend Engineer", "w": "DE", "v": "good fit", "score": 50, "why": [], "has": [], "miss": [], "first": days(1), "where": "Berlin", "u": "https://example.com"}

    def titles(*rows):
        jobs = {f"{s}/b/{n}": {**job, "s": s, "b": "b", "id": str(n), "c": c, **more} for n, (s, c, more) in enumerate(rows)}
        me = types.SimpleNamespace(p=p, cfg={"mail": {"daily_min_score": 30}, "page": {"days": 30}}, jobs=jobs, list={"gh/b", "an/b"}, group=lambda r: "|".join(core.same_job(r["w"], r["c"], r["t"])))
        return sorted((r["s"], r["c"], r["t"]) for _, r in page.shown(me))
    assert titles(("an", "Acorn SE", {}), ("gh", "Acorn", {})) == [("gh", "Acorn", "Backend Engineer")]
    assert titles(("an", "Acorn SE", {}), ("gh", "Acorn", {"gone": "2026-01-01"})) == []           # closed at the company: closed everywhere
    assert titles(("an", "Acorn SE", {"t": "Data Engineer"}), ("gh", "Acorn", {})) == [("an", "Acorn", "Data Engineer"), ("gh", "Acorn", "Backend Engineer")]
    assert titles(("an", "Birch AG", {"first": days(15)}), ("gh", "Acorn", {"first": days(15)})) == [("gh", "Acorn", "Backend Engineer")]       # nobody says when the first one was closed
    assert titles(("an", "Acorn SE", {}), ("lv", "Acorn", {})) == [("an", "Acorn", "Backend Engineer")]                                        # the company left the list: an old record hides nothing
    assert titles(("an", "Acorn SE", {}), ("lv", "Acorn", {"gone": "2026-01-01"})) == []           # but it knew that this job was closed


def test_freehire(web, folder):
    row = lambda n, title, company="Acorn", where="", lands=("de",), **more: {"public_slug": f"job-{n}", "title": title, "company": company, "company_slug": company.lower(), "location": where, "cities": ["Berlin"], "countries": list(lands),
                                                                              "created_at": DAY(1), "apply_url": f"https://freehire.me/api/v1/go/{n}", "description": AD, "enrichment": {"employment_type": "full_time"}, **more}
    rows, meta = [], {}
    calls = web(lambda url, _: {"data": rows, "meta": {"total": len(rows), **meta}})
    p, board = core.profile(core.read_kit(folder)), lambda b: sources.Board("fh", b, "", "all", "-")
    found = lambda b: [(j.id, spot, firm) for j, spot, title, firm, *_ in sources.read_board(p, board(b), {}, set()).new]
    ids = lambda *n: [sites.short(f"job-{i}") for i in n]
    rows[:] = [row(1, "Backend Engineer"), row(2, "Data Engineer", "Jobgether"), row(3, "Cloud Engineer", apply_url="http://x.example"), row(4, "Data Engineer", where="Wroclaw", lands=("de", "pl")),
               row(5, "Platform Engineer", where="Remote", lands=("de", "pl")), row(6, "Machine Learning Engineer", where="Aurich, DE, 26607", lands=("de", "us")), row(7, "Koch")]
    assert found("de-software") == [(i, "DE", "Acorn") for i in ids(1, 5, 6)]                        # no recruiter, no open link, not Wroclaw
    assert "countries=DE" in calls[0] and "company_slug" not in calls[0] and "category=software_engineering" in calls[0]
    rows[:] = [row(1, "Backend Engineer", "Autodesk", "Noida", ("in",))]
    assert found("in-cloud") == [(ids(1)[0], "IN", "Autodesk")] and "company_slug=" in calls[-1] and "autodesk" in calls[-1]
    rows[:] = [row(1, "Backend Engineer", "Apply-careers-hsbc-com", "Pune", ("in",))]
    assert found("in-cloud") == [(ids(1)[0], "IN", "HSBC")]                                          # our name for it
    rows[:] = [row(1, "Backend Engineer", where="Remote - Europe", lands=("fr", "pl")), row(2, "Backend Engineer", where="Remote - Europe", lands=("fr", "de"))]
    assert found("eu-data") == [(ids(1)[0], "EU", "Acorn")]                                          # the second one comes with the list of Germany
    rows[:] = [row(1, "Backend Engineer", "Oracle", "London", ("gb",)), row(2, "Backend Engineer", "Adobe", "Derby", ("gb",)), row(3, "Backend Engineer", "Adobe", "London, Berlin", ("de", "gb")), row(4, "Backend Engineer", "Adobe", "Dubai", ("ae", "in"))]
    r = sources.read_board(p, board("ab-software"), {}, set())
    assert [(j.id, spot, firm, j.where) for j, spot, title, firm, *_ in r.new] == [(ids(1)[0], "AB", "Oracle", "London"), (ids(2)[0], "AB", "Adobe", "Derby ; United Kingdom")]      # the others come with the lists of Germany and India
    asked = lambda url: set(url.partition("company_slug=")[2].partition("&")[0].split(","))
    assert "countries=GB,IE" in calls[-1] and {"oracle", "adobe"} <= asked(calls[-1])
    rows[:] = []
    assert not found("in-software") and "autodesk" in asked(calls[-1]) and "oracle" not in asked(calls[-1])               # "+": its own list is read for India
    meta["ignored_params"] = ["category"]
    r = sources.read_board(p, board("de-data"), {}, set())
    assert (r.state, r.error) == ("error", "LookupError")


def test_test_portals_of_companies_are_left_out(web):
    row = lambda n, source, ref: {"public_slug": f"job-{n}", "title": "Backend Engineer", "company": "Acorn", "company_slug": "acorn", "location": "Pune", "countries": ["in"], "created_at": DAY(1), "apply_url": "https://example.com",
                                  "source": source, "external_id": ref, "last_seen_at": DAY(3) + "T10:00:00Z"}
    portal = lambda name: f"{name}.fa.ocs.oraclecloud.com/CX_1:77"
    rows = [row(i, "oracle", portal(x)) for i, x in enumerate(["acorn", "acorn-dev9", "fa-acorn-dev2-saas", "acorn-test", "acorn-dev-saas", "devon"])] + [row(8, "successfactors", "internaljobs.acorn.com:5"), row(9, "greenhouse", "acorn-development:5")]
    web(lambda url, _: {"data": rows, "meta": {"total": len(rows)}})
    jobs = read("fh", "in-web")[0]
    assert [j.ref for j in jobs] == ["oracle|" + portal("acorn"), "oracle|" + portal("devon"), "greenhouse|acorn-development:5"] and {j.seen for j in jobs} == {DAY(3)}


def test_only_a_clear_answer_closes_a_job(monkeypatch):
    calls = []

    def call(system, url, *_, **__):
        calls.append(url)
        got = next((v for k, v in answers.items() if k in url), 404)
        if isinstance(got, int):
            raise sources.urllib.error.HTTPError(url, got, "", {}, None)
        if isinstance(got, Exception):
            raise got
        return got, None
    monkeypatch.setattr(sources, "call", call)
    monkeypatch.setattr(sites, "allowed", lambda url: "refuses" not in url)
    answers = {"acorn/jobs/1": {"id": 1}, "acorn/jobs/3": 429, "acorn/jobs/4": sources.Paused(), "acorn/u-1": {"id": "u-1"}, "job-board/acorn": {"jobs": [{"id": "a-1"}]}, "job-board/birch": 403,
               'Id="7"': {"items": [{"Id": "7"}]}, 'Id="8"': {"items": []}, 'Id="9"': 302}
    ask = lambda *refs: [sources.still_open(x, lists) for x in refs]
    lists = {}
    assert ask("greenhouse|acorn:1", "greenhouse|acorn:2", "greenhouse|acorn:3", "greenhouse|acorn:4") == [True, False, None, None]
    assert ask("lever|acorn:u-1", "lever|acorn:u-2") == [True, False]
    calls.clear()
    assert ask("ashby|acorn:a-1", "ashby|acorn:a-2", "ashby|birch:a-1", "ashby|birch:a-2", "ashby|elm:a-1") == [True, False, None, None, None] and len(calls) == 3          # a whole board that is missing says nothing
    assert ask(*(f"oracle|x.oraclecloud.com/CX_1:{i}" for i in (7, 8, 9)), "oracle|refuses.com/CX_1:7") == [True, False, None, None]
    calls.clear()
    assert ask("", "workday|acorn:1", "greenhouse|a b:1", "greenhouse|../x:1", "oracle|x/y/z:1", "lever|acorn:1/2") == [None] * 6 and not calls


def test_closed_jobs_of_an_index_leave_and_stay_away(folder, monkeypatch, capsys):
    p, days = core.profile(core.read_kit(folder)), lambda n: state.stamp(state.now() - run.datetime.timedelta(days=n))
    make = lambda i, **more: {"s": "fh", "b": "in-web", "id": i, "t": f"Backend Engineer {i}", "c": "Acorn", "w": "IN", "v": "good fit", "score": 50, "why": [], "has": [], "miss": [], "first": days(1), "where": "Pune", "u": "https://example.com", "ref": f"greenhouse|acorn:{i}", **more}
    rows = [make("open"), make("closed"), make("nobody"), make("low", w="AB"), make("done", asked=days(0)), make("old", asked=days(2)), make("gone", gone="2026-01-01"), make("plain", ref=""), make("other", b="in-data")]
    me = types.SimpleNamespace(p=p, cfg={"links": {"per_search": 3, "seconds": 9}, "mail": {"daily_min_score": 30}, "page": {"days": 30}}, jobs={f"fh/{r['b']}/{r['id']}": r for r in rows}, list={"fh/in-web", "fh/in-data"},
                               group=lambda r: "|".join(core.same_job(r["w"], r["c"], r["t"])))
    asked = []
    monkeypatch.setattr(sources, "still_open", lambda ref, _: asked.append(ref.rpartition(":")[2]) or {"closed": False, "nobody": None}.get(asked[-1], True))
    run.Run.confirm(me, {"fh/in-web"})
    assert asked == ["closed", "nobody", "old"] and "links: 3 checked, 1 closed, 1 without an answer" in capsys.readouterr().out
    run.Run.confirm(me, {"fh/in-web"})
    assert asked[3:] == ["open", "low"]                                                              # the page first, each job once a day
    today, get = state.stamp()[:10], lambda i: me.jobs[f"fh/in-web/{i}"]
    assert get("closed")["dead"] == today and get("open")["checked"] == today and "checked" not in get("nobody") and "gone" not in get("nobody")

    # the index still lists all of them
    kept = {}
    me.st, me.boards, me.status, me.run = types.SimpleNamespace(seen=lambda *_: {i: ["2026-01-01", ""] for i in ("open", "closed", "gone")}, save_seen=lambda s, b, seen: kept.update(seen)), {}, {}, {}
    me.cfg |= {"due_minutes": {"fh": 60}, "keep_days": {"ids_of_closed_jobs": 60}}
    r = sources.Reading(None)
    r.ids, r.complete, r.facts = {"open", "closed", "gone"}, True, {"open": ("lever|acorn:9", "2026-12-01"), "unknown": ("", "2026-12-01")}
    run.Run.absorb(me, "fh/in-web", True, r)
    assert get("closed")["gone"] and "gone" not in get("gone") and (get("open")["ref"], get("open")["seen"]) == ("lever|acorn:9", "2026-12-01") and me.boards["fh/in-web"]["reader"] == sites.READER["fh"]


def test_last_sign_of_life():
    sign = lambda **r: page.last_sign({"s": "fh", "first": DAY(20) + "T10:00:00Z", **r})
    assert sign(seen=DAY(9)) == (DAY(9), True) and sign(seen=DAY(6)) == (DAY(6), False) and sign(seen=DAY(9), checked=DAY(1)) == (DAY(1), False)
    assert sign() == ("", False) and sign(s="gh", seen=DAY(9)) == ("", False)                         # stored before the index told the day: nobody knows yet
    assert sign(s="an") == ("", True) and sign(s="an", first=DAY(3) + "T10:00:00Z") == ("", False)


def test_a_new_reader_reads_all_pages_again(monkeypatch):
    asked, full = {}, lambda h, **more: {"full": state.stamp(state.now() - run.datetime.timedelta(hours=h)), "etags": {"no tag": ""}, **more}
    monkeypatch.setattr(sources, "read_board", lambda p, b, etags, *_: asked.update({b: not etags}) or (None, types.SimpleNamespace(state="ok"))[1])
    boards = {"fh/new": full(1, reader=sites.READER["fh"]), "fh/before": full(1), "fh/late": full(13, reader=sites.READER["fh"]), "or/x": full(7, reader=sites.READER[""]), "or/y": full(5, reader=sites.READER[""]), "ef/x": full(13, reader=sites.READER[""]), "gh/before": full(1)}
    me = types.SimpleNamespace(boards=boards, status={}, p=None, forget=lambda n: None, list={n: n for n in boards}, st=types.SimpleNamespace(seen=lambda *_: {}), cfg={"full_hours": {"or": 6, "fh": 12}})
    monkeypatch.setattr(sites, "line", lambda system, token: system)
    list(run.Run.read(me, list(boards)))
    assert asked == {"fh/new": False, "fh/before": True, "fh/late": True, "or/x": True, "or/y": False, "ef/x": False, "gh/before": True}


def test_names_of_the_index():
    words = [x for line in open(sites.COMPANIES, encoding="utf-8") if not line.startswith("#") for x in line.split()]
    slugs = [x.partition("=")[0].lstrip("+") for x in words]
    assert all(core.re.fullmatch(r"\+?[a-z0-9-]+=\S+", x) for x in words) and len(slugs) == len(set(slugs)) > 300
    assert len(sites.ours("in")) == sum(x[0] != "+" for x in words) < len(sites.ours()) == len(words)


def test_companies_and_their_hidden_jobs(folder):
    p, now = core.profile(core.read_kit(folder)), state.stamp()
    job = {"t": "Backend Engineer", "w": "DE", "v": "good fit", "score": 50, "why": [], "has": [], "miss": [], "first": now, "where": "Berlin", "u": "https://example.com", "d": ""}
    rows = [("gh/b/1", "Acorn", {}), ("gh/b/2", "Acorn", {"t": "Data Engineer", "v": "long shot", "why": ["8+ years"]}), ("gh/b/3", "Acorn", {"t": "Koch", "v": None, "out": "title"}), ("gh/b/4", "Acorn", {"t": "Cloud Engineer", "gone": "2026-01-01"}),
            ("gh/b/5", "Acorn", {"t": "ML Engineer", "v": "unsure", "score": 3}), ("fh/x/1", "Acorn SE", {}), ("fh/x/2", "Acorn SE", {"t": "Cloud Engineer"}), ("fh/x/3", "Birch AG", {"w": "IN"}),
            ("lv/old/1", "Birch AG", {"w": "IN"})]                # a board that left the list
    jobs = {k: {**job, "s": k[:2], "b": k.split("/")[1], "id": k[-1], "c": c, **more} for k, c, more in rows}
    boards = {f"{s}/{b}": sources.Board(s, b, name, "all", "-") for s, b, name in (("gh", "b", "Acorn"), ("lv", "c", "Cedar"), ("fh", "x", ""))}
    me = types.SimpleNamespace(p=p, cfg={"mail": {"daily_min_score": 30}, "page": {"days": 30}}, jobs=jobs, list=boards, boards={"lv/c": {"trouble": now}}, group=lambda r: "|".join(core.same_job(r["w"], r["c"], r["t"])))
    acorn, birch, cedar, elm = json.loads(page.companies(me, page.shown(me), ["Elm"]))["companies"]
    assert (acorn["open"], acorn["page"], acorn["english"], acorn["via"], acorn["link"]) == (4, 1, 3, ["Greenhouse"], "https://job-boards.greenhouse.io/b")      # the job closed at the company is not open in a copy
    assert [(x[0], x[3]) for x in acorn["hidden"]] == [("Data Engineer", "8+ years"), ("ML Engineer", "few of your skills"), ("Koch", page.TITLE["title"])]
    assert (birch["name"], birch["open"], birch["page"], birch["via"], birch["where"]) == ("Birch AG", 1, 1, ["freehire.me"], ["IN"])
    assert cedar["trouble"].startswith("cannot be read since") and cedar["open"] == 0 and elm["via"] == ["freehire.me"]


def test_sitemap(web, folder):
    top, names = "https://corporate.aboutyou.de/en/career", ("about-you-se-co-kg-senior-ai-engineer-recommendations-all-genders-hamburg-or-berlin-germany", "data-engineer-all-genders-hamburg-germany", "buyer-all-genders-hamburg-germany")
    files = {"en.xml": "<urlset>" + "".join(f"<url><loc>{top}/{x}</loc><lastmod>2026-12-23</lastmod></url>" for x in ("benefits", *(f"jobs/{n}" for n in names))) + "</urlset>"}
    page = f"<html><script>Fluent German required</script><nav>Fluent German required</nav><main><style>x</style><p>{AD}</p></main></html>"
    calls = web(lambda url, _: files.get(url.rpartition("/")[2], page).encode())
    r = sources.read_board(core.profile(core.read_kit(folder)), sources.Board("sm", "aboutyou", "ABOUT YOU", "all", "DE"), {}, set())
    a, b, buyer = r.new
    assert (a[0].where, a[0].date, a[0].url) == ("Hamburg or Berlin Germany", "", f"{top}/jobs/{names[0]}") and a[1:4] == ("DE", "Senior AI Engineer Recommendations", "ABOUT YOU")
    assert b[1:3] == ("DE", "Data Engineer") and buyer[4] == "title" and r.complete and len(r.ids) == 3
    assert "Python" in a[5] and "German" not in a[5] and calls[-1] != f"{top}/jobs/{names[2]}"              # only the job itself, and no page for a title that does not fit


def test_portal(web, folder, monkeypatch):
    """Sites with title and place in every address: only the places we look at, the date and the real title from the page, and no page for a title that does not fit."""
    monkeypatch.setattr(sites, "PORTALS", {"acorn": "jobs.acorn.example", "birch": ("jobs.birch.example", "birch.example")})
    names = {"acorn": ["job/bengaluru/data-engineer-c/44/101", "job/berlin/data-engineer/44/102", "job/pune/pastry-chef/44/103", "job/pune/old-data-engineer/44/104", "de/job/bengaluru/dateningenieur/44/101",
                       "job/hyderabad/data-engineer-abroad/44/105", "job/oslo-ohio/data-engineer/44/108", "job/tokyo/data-engineer/44/109", "job/noida/data-engineer-empty/44/106", "job/noida/data-engineer-closed/44/107", "about/india"],
             "birch": ["careers/job/201-data-engineer-bangalore-india?domain=birch.example&amp;x=1", "careers/job/202-data-engineer-berlin-germany?domain=birch.example"]}
    ago = lambda n: sites.before(n)
    ad = lambda title, date, city="Bengaluru", land="IN": '<script type="application/ld+json">' + json.dumps({"@type": "JobPosting", "title": title, "datePosted": date, "description": f"<p>{AD}</p>",
                                                          "jobLocation": [{"address": {"addressLocality": city, "addressCountry": land}}]}) + "</script>"
    pages = {"102": ad("Data Engineer", ago(4), "BERLIN", "Germany"), "108": ad("Data Engineer", ago(4), "Oslo", "Norway"), "202-data-engineer-berlin-germany": ad("Data Engineer", ago(4), "Berlin", "DE"), "101": ad("Data Engineer (C++ &amp; Python)", ago(2)), "104": ad("Data Engineer", ago(45)), "105": ad("Data Engineer", ago(1), "Hyderabad", "Pakistan"), "109": ad("Data Engineer", ago(1), "Tokyo", "Japan"), "106": "<p>Sorry</p>",
             "201-data-engineer-bangalore-india": ad("Data Engineer II", ago(3) + "T06:00:00", land={"@type": "Country", "name": "IN"})}

    def answer(url, _):
        if "sitemap.xml" in url:
            b = "birch" if "birch" in url else "acorn"
            return ("<urlset>" + "".join(f"<url><loc>https://jobs.{b}.example/{x}</loc></url>" for x in names[b]) + "</urlset>").encode()
        if url.endswith("/107"):
            raise sources.urllib.error.HTTPError(url, 404, "", {}, None)
        return pages[url.partition("?")[0].rpartition("/")[2]].encode()
    calls, p = web(answer), core.profile(core.read_kit(folder))
    read = lambda b, known=frozenset(): sources.read_board(p, sources.Board("sm", b, b.title(), "all", "IN"), {}, set(known))
    r = read("acorn")
    a = next(x for x in r.new if x[0].id == "101")
    assert (a[2], a[0].where, a[0].date, a[1], a[4]) == ("Data Engineer (C++ & Python)", "Bengaluru, India", ago(2), "IN", None) and "Python" in a[5]
    assert r.ids == {"101", "102", "103", "104", "105", "106", "107", "108", "109"} and r.complete and r.old == ["104"] and sorted(r.outside) == ["105", "107", "109"] and r.failed["106"][1] is None and set(r.failed) == r.late == {"106"}
    assert [(x[0].where, x[1]) for i in ("102", "108") for x in r.new if x[0].id == i] == [("Berlin, Germany", "DE"), ("Oslo, Norway", "AB")]
    assert next(x for x in r.new if x[0].id == "103")[4] == "title" and not any("pastry" in u for u in calls)
    n = len(calls)
    assert not read("acorn", r.ids).new and len(calls) == n + 1                                             # known jobs: only the sitemap
    names["acorn"].pop(0)
    names["acorn"].pop(3)
    assert "101" not in read("acorn", r.ids).ids                                                            # gone from the list = closed
    b, berlin = read("birch").new
    assert berlin[1] == "DE"
    assert (b[2], b[0].id, b[0].date, b[0].url) == ("Data Engineer II", "201", ago(3), "https://jobs.birch.example/careers/job/201-data-engineer-bangalore-india?domain=birch.example&x=1")
    names["acorn"] = ["about/india"]
    assert read("acorn").state == "error"                                                                   # another kind of file closes nothing


def test_titled(web, folder, monkeypatch):
    """Sites with only the title in the address: the page of a fitting title is opened, once, and says where the job is."""
    monkeypatch.setattr(sites, "TITLED", {"acorn": "jobs.acorn.example"})
    top, ago = "https://jobs.acorn.example", sites.before
    ad = lambda date, *spots: '<script type="application/ld+json">' + json.dumps({"@type": "JobPosting", "title": "Data Engineer &amp; more", "datePosted": date, "description": f"<p>{AD}</p>",
                              "jobLocation": [{"@type": "Place", "address": {"addressLocality": a, "addressCountry": b}} for a, b in spots]}) + "</script>"
    files = {"/sitemap.xml": [top + "/global/en/sitemap1.xml", top + "/global/en/sitemap2.xml", "https://other.example/sitemap3.xml"],
             "/global/en/sitemap1.xml": [f"{top}/global/en/job/R{i}/Data-Engineer" for i in range(1, 8)] + [top + "/global/en/job/R9/Pastry-Chef"],
             "/global/en/sitemap2.xml": [top + "/global/de/job/R1/Dateningenieur", top + "/global/en/job/R8/Data-Engineer-Caf\u00e9\u00ae", top + "/global/en/about"]}
    pages = {"R1": ad(ago(2), ("Austin", "United States of America"), ("BENGALURU", "India")), "R2": ad(ago(2), ("Toronto", "Canada")), "R3": ad(ago(2), ("Berlin", "United States of America")), "R4": ad(ago(40), ("Munich", "Germany")),
             "R5": ad(ago(2), ("Dublin", "Ireland")), "R6": "<p>Sorry</p>", "R8": ad("", ("Hamburg", "DE"))}

    def answer(url, _):
        path = url.removeprefix(top)
        if path in files:
            return ("<x>" + "".join(f"<loc>{x}</loc>" for x in files[path]) + "</x>").encode()
        i = path.split("/")[4]
        if i not in pages:
            raise sources.urllib.error.HTTPError(url, 410, "", {}, None)
        return pages[i].encode()
    calls, p = web(answer), core.profile(core.read_kit(folder))
    read = lambda known=(): sources.read_board(p, sources.Board("sm", "acorn", "Acorn", "all", "-"), {}, set(known))
    r = read()
    assert {j.id: (spot, j.where, title) for j, spot, title, *_ in r.new} == {"R1": ("IN", "Bengaluru, India ; Austin, United States of America", "Data Engineer & more"), "R5": ("AB", "Dublin, Ireland", "Data Engineer & more"),
                                                                             "R8": ("DE", "Hamburg, Germany", "Data Engineer & more")}
    assert sorted(r.outside) == ["R2", "R3", "R7"] and r.old == ["R4"] and r.late == {"R6"} and r.failed["R6"][1] is None and r.complete
    assert "R9" not in r.ids and not any("Pastry" in u or "other.example" in u for u in calls) and all(u.isascii() for u in calls)
    n = len(calls)
    assert not read(r.ids).new and len(calls) == n + 3                                                       # known: only the three files of the sitemap
    files["/global/en/sitemap2.xml"] = None                                                                 # one file fails: nothing is closed
    assert read(r.ids).state == "error"
    files["/sitemap.xml"] = [top + "/about"]
    assert read().state == "error"
