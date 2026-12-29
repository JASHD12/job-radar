"""Readers for the open job systems. Greenhouse gh, Ashby as, Lever lv. The others are in sites.py."""
import collections, gzip, json, re, threading, time, urllib.error, urllib.request
from urllib.parse import urlsplit
from . import core
from .core import clean, place, strings, title_out, vague

Job = collections.namedtuple("Job", "system board id company title where country date url text kind ref seen", defaults=[""] * 3)       # ref: "greenhouse|company:id", where a list of many companies found the job. seen: the day on which it saw the job for the last time
Board = collections.namedtuple("Board", "system token name group home")
NOT_FULL = re.compile(r"(?i)\b(intern(?:ship)?|contract(?:or)?|part[\s_-]?time|temporary|freelance\w*|apprentic\w*|working student)\b")   # for Job.kind
SPACING = {"gh": 0.13, "as": 0.2, "lv": 1.0, "pe": 0.4, "xf": 1.0, "rc": 1.0, "wk": 1.0, "le": 1.0, "wd": 3.0, "or": 1.0, "ef": 1.5, "am": 3.0, "ap": 1.0, "an": 2.0, "fh": 0.6, "sm": 1.0}        # seconds between two calls to one host
INDEXES = {"an": 10, "fh": 40}                                   # lists with jobs of many companies -> days to remember a job that is not in the answer any more
ONE_HOST = {"gh", "as", "lv", "le", "pe", "wk"}                  # all companies of these systems share one host
_lock, _next, paused = threading.Lock(), collections.defaultdict(float), {}
strict = None                                                    # the mode doctor puts sites.allowed here


class Refused(Exception):
    """robots.txt does not allow this address."""


class Paused(Exception):
    """This host asked for a break (429)."""


def call(system, url, etag=None, body=None, raw=False):
    """-> (answer, etag). The answer is None when nothing changed since that etag. body: data to post. raw: bytes instead of JSON."""
    if strict and system and not strict(url):                    # without a system: robots.txt itself, and the link that look() has checked already
        raise Refused
    host = system if system in ONE_HOST else urlsplit(url).netloc.partition(".")[2] if system == "wd" else urlsplit(url).netloc        # Workday counts per cluster: wd3, wd5
    if host in paused:
        raise Paused
    with _lock:
        wait = max(0.0, _next[host] - time.time())
        _next[host] = max(_next[host], time.time()) + SPACING.get(system, 1.0)
    time.sleep(wait)
    ask = urllib.request.Request(url, headers={"User-Agent": "job-board-check/1.0", "Accept-Encoding": "gzip", **({"If-None-Match": etag} if etag else {}), **({"Content-Type": "application/json"} if body else {})},
                                 data=json.dumps(body).encode() if body else None)
    try:
        with urllib.request.urlopen(ask, timeout=20 if system in ONE_HOST else 40) as r:
            got = r.read()
            got = gzip.decompress(got) if r.headers.get("Content-Encoding") == "gzip" else got
            return got if raw else json.loads(got), r.headers.get("ETag")
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None, etag
        if e.code == 429:
            paused[host] = e.headers.get("Retry-After") or ""
            raise Paused from None
        raise


# ---- one list address per board ----
def addresses(system, b):
    if system in sites.FILES:
        return sites.addresses(system, b)
    return {"gh": [f"https://boards-api.greenhouse.io/v1/boards/{b}/jobs"], "as": [f"https://api.ashbyhq.com/posting-api/job-board/{b}"],
            "lv": [f"https://api.lever.co/v0/postings/{b}?mode=json"]}[system]


def greenhouse(b, data):
    for j in data["jobs"]:
        where = (j.get("location") or {}).get("name") or ""
        if vague(where):                                         # Cloudflare: place "Hybrid", the city stands in the extra field "Job Posting Location"
            where = " ; ".join([where] + [v for m in j.get("metadata") or [] if "location" in str(m.get("name")).lower() for v in strings(m.get("value"))])
        yield Job("gh", b, str(j["id"]), j.get("company_name") or b, j["title"], where, "",
                  (j.get("first_published") or j.get("updated_at") or "")[:10], j["absolute_url"], None)


def offices(j):
    """Greenhouse only: where a job without any place belongs. Its own page says, for example, "India Locations"."""
    page, _ = call("gh", f"https://boards-api.greenhouse.io/v1/boards/{j.board}/jobs/{j.id}")
    return " ; ".join(o.get("name") or "" for o in page.get("offices") or [])


def ashby(b, data):
    for j in data["jobs"]:
        spots = [j] + (j.get("secondaryLocations") or [])
        land = [((s.get("address") or {}).get("postalAddress") or {}).get("addressCountry") or "" for s in spots]
        yield Job("as", b, j["id"], b, j["title"], " ; ".join([s.get("location") or "" for s in spots] + [core.COUNTRY.get(x.lower(), x) for x in land]),
                  "", (j.get("publishedAt") or "")[:10], j["jobUrl"], j.get("descriptionHtml") or "", j.get("employmentType") or "")


def lever(b, data):
    for j in data:
        c = j.get("categories") or {}
        text = "\n".join([j.get("description") or ""] + [f"{x.get('text') or ''}\n{x.get('content') or ''}" for x in j.get("lists") or []]
                         + ["Additional information\n" + (j.get("additional") or "")])
        yield Job("lv", b, j["id"], b, j.get("text") or "", " ; ".join(x or "" for x in [c.get("location")] + (c.get("allLocations") or [])), j.get("country") or "",
                  time.strftime("%Y-%m-%d", time.gmtime((j.get("createdAt") or 0) / 1000)), j["hostedUrl"], text, c.get("commitment") or "")


OPEN = {"gh": greenhouse, "as": ashby, "lv": lever}               # one robots.txt for all companies of a system


def full_text(j):
    if j.text is not None:
        return clean(j.text)
    if j.system in sites.PAGES:
        return clean(sites.full_text(j))
    return clean(call("gh", f"https://boards-api.greenhouse.io/v1/boards/{j.board}/jobs/{j.id}")[0].get("content"))


def companies(path):
    """Lines of companies.txt: system group home token[=Name] ..."""
    lines = [x.split("#")[0].split() for x in open(path, encoding="utf-8")]
    return [Board(x[0], t.partition("=")[0], t.partition("=")[2].replace("_", " "), x[1], x[2]) for x in lines if x for t in x[3:]]


def listing(board, etags, known, stop=float("inf")):
    """-> (jobs, new etags, complete?) or None when nothing changed. `complete` = really all open jobs of the board."""
    if board.system in sites.PAGES:
        jobs, whole = sites.listing(board.system, board.token, known, stop)
        return jobs, {"no tag": ""}, whole                       # without any tag the next reading would take all pages again
    urls, raw = addresses(board.system, board.token), {"raw": True} if board.system in sites.XML else {}
    got = [call(board.system, u, etags.get(u), **raw) for u in urls]
    if all(data is None for data, _ in got):
        return None
    got = [x if x[0] is not None else call(board.system, u, **raw) for u, x in zip(urls, got)]
    new = {u: tag for u, (_, tag) in zip(urls, got) if tag}
    if board.system in sites.FILES:
        return list(sites.FILES[board.system](board.token, *(data for data, _ in got))), new or {"no tag": ""}, True
    return list(OPEN[board.system](board.token, got[0][0])), new, True


def whole(s):
    """Half characters, as broken ads contain them, cannot be saved."""
    return str(s).encode("utf-8", "replace").decode()


class Reading:
    """What one board gave: `ids` of all open jobs, `new` = [(job, place, title, company, reason dropped, text)], `late` = ids to read again, `failed` = those of them with a broken text, `refused` = the host asked for a break before all texts were read."""
    def __init__(self, board):
        self.board, self.state, self.error, self.etags, self.ids, self.complete, self.refused = board, "ok", "", {}, set(), False, False
        self.new, self.late, self.failed, self.outside, self.old = [], set(), {}, [], []
        self.facts = {}                                          # id -> (ref, seen), also of jobs that are known


def read_board(p, board, etags, known, since="", again=(), stop=float("inf")):
    """Read one board. Runs in a thread, so it judges titles but no ad texts. since: older jobs are only noted as seen (first reading)."""
    r = Reading(board)
    try:
        got = listing(board, {} if again else etags, known if etags and not again else (), stop)      # without ETags all pages: only then closed jobs are noticed
        if got is None:
            r.state = "unchanged"
            return r
        jobs, r.etags, r.complete = got
        for j in jobs:
            if not re.fullmatch(r"[\w.-]{1,100}", j.id):
                continue
            r.ids.add(j.id)
            if j.seen:
                r.facts[j.id] = (whole(j.ref)[:200], j.seen)
            if j.id in known and j.id not in again:
                continue
            known_as = j.id
            spot, title, firm = None, re.sub(r"[\s_]+", " ", whole(j.title or "")[:300]).strip(), board.name or whole(j.company)
            try:
                # cut to lengths at which no strange text can slow the patterns down (tested)
                bare = j.system == "sm" and j.board in sites.TITLED
                spot = "?" if bare else place(j.where[:3000], j.country, board.home)
                if not spot and j.date >= since and j.system == "gh" and vague(j.where[:3000]) and not title_out(p, title, firm):
                    spot = place(offices(j)[:3000], "", board.home)
                    if not spot:
                        r.outside.append(j.id)                   # its page was read: do not read it again in every run
                index = board.system in INDEXES
                far = spot in core.FAR
                if not spot or (spot == "IN" or far) and board.group == "europe" or index and (spot if far else "") != {"ab": "AB", "ww": "WW"}.get(board.token[:board.token.find("-")], ""):      # outsourcing firms count only in Germany and remote in Europe
                    if index:
                        r.outside.append(j.id)                   # noted as seen, or every search would take all pages again
                    continue
                if j.date and j.date < (max(since, sites.before(30)) if far else since):
                    r.old.append(j.id)
                    continue
                why = title_out(p, title, firm) or ("contract" if NOT_FULL.search(core.FULL.sub(" ", j.kind)) else None)
                if why and bare:                                 # thousands, and it costs nothing to look at the title again
                    r.ids.discard(j.id)
                    continue
                if why and (index or far):
                    r.outside.append(j.id)                       # thousands of other jobs are not worth keeping
                    continue
                if not why and time.time() > stop:
                    r.late.add(j.id)
                    continue
                if not why and sites.on_page(j):             # date, real title and place stand only on the page
                    j, text = sites.advert(j)
                    if not j:
                        r.outside.append(known_as)
                        continue
                    spot = place(j.where[:3000])
                    far = spot in core.FAR
                    if j.date and j.date < (max(since, sites.before(30)) if far else since or sites.before(30)):
                        r.old.append(j.id)
                        continue
                    title = re.sub(r"[\s_]+", " ", whole(j.title)[:300]).strip()
                    why = title_out(p, title, firm)
                    j = j._replace(text=text)
                    if why and far:
                        r.outside.append(j.id)
                        continue
                text = None if why else whole(full_text(j)[:40000])
                if spot == "WW" and not page.visa_sign(text, j.where, firm):
                    r.outside.append(j.id)                       # no sign of a visa: only noted as seen
                    continue
                r.new.append((j._replace(text=None), spot, title, firm, why, text))
            except Paused:
                r.late.add(j.id)
                r.refused = True
            except Exception:                                    # one broken ad never stops the board
                r.late.add(j.id)
                r.failed[j.id] = (j._replace(text=None), None if sites.on_page(j) or spot == "WW" else spot, title, firm)          # a page without a job: never shown
    except sites.Cut:
        r.state = "cut"
    except Paused:
        r.state, r.error = "error", "429"
    except urllib.error.HTTPError as e:
        r.state, r.error = "error", str(e.code)
    except Exception as e:                                       # one broken board never stops the others
        r.state, r.error = "error", type(e).__name__
    return r


def still_open(ref, lists):
    """Ask the company itself about a job from a list of many companies. -> True, False, or None when nobody knows: only a clear answer closes a job.
    lists: the answers of Ashby in this search, which gives only whole boards."""
    system, _, x = ref.partition("|")
    firm, _, i = x.rpartition(":")
    try:
        if not re.fullmatch(r"[\w.-]+(?:/[\w.-]+)?" if system == "oracle" else r"[\w.-]+", firm) or not re.fullmatch(r"[\w-]+", i):
            return None
        if system == "greenhouse":
            return bool(call("gh", f"https://boards-api.greenhouse.io/v1/boards/{firm}/jobs/{i}")[0])
        if system == "lever":
            return bool(call("lv", f"https://api.lever.co/v0/postings/{firm}/{i}?mode=json")[0])
        if system == "ashby":
            if firm not in lists:
                lists[firm] = None                               # a refusal counts for all its jobs
                lists[firm] = {j["id"] for j in call("as", addresses("as", firm)[0])[0]["jobs"]}
            return None if lists[firm] is None else i in lists[firm]
        if system == "oracle":
            host, _, site = firm.partition("/")
            url = sites.oracle_job(host, site, i)
            return bool(call("or", url)[0]["items"]) if sites.allowed(url) else None
    except urllib.error.HTTPError as e:
        return False if e.code == 404 and system in ("greenhouse", "lever") else None
    except Exception:                                            # also Paused
        return None


from . import page, sites  # noqa: E402  at the end: they need call(), INDEXES and Job
