"""Throwaway: does a plain client get an answer from these public job lists? Prints name, status, number of jobs, first title."""
import concurrent.futures, gzip, html, json, re, time, urllib.error, urllib.request, xml.etree.ElementTree as ET
from urllib.parse import urlsplit
UA = "job-board-check/1.0"
PERS, SF, WD = ['personio', '1komma5grad', 'everphone', 'merantix', 'merantix-momentum', 'docuware', 'cloover', 'tawo-gmbh', 'liveeo-gmbh', 'mercanis', 'q-ant-gmbh', 'rulemapping', 'carbmee', 'flex-capital-management-gmbh', 'baupal-gmbh', 'green-fusion', 'semron', 'real-digital', 'matrix42', 'legalhero', 'pair', 'polarise', 'spread-gmbh', 'traide-ai', 'juna-ai', 'kugu', 'workist-gmbh', 'vivid', '7learnings', 'studysmarter', 'westwing', 'miles-mobility', 'reverion', 'unternehmertum', 'planqc-gmbh', 'autarcenergy', 'exmox-gmbh', 'metergrid', 'tngtech', 'codecentric', 'cylib-gmbh', 'filics', 'magazino', 'voltfang', 'ottonova', 'terralayr', 'capmo', 'entrix', 'wandelbots', 'adsquare', 'userlane', 'getquin', 'verivox', 'auxmoney-gmbh', 'accure', 'demodesk-gmbh', 'qaware', 'smartbroker', 'wire-1', 'audi-business-innovation-gmbh', 'kipu-quantum', 'node-energy', 'octonomy-ai', 'climedo', 'twaice', 'hypatos-gmbh', 'banxware', 'edgeless-systems', 'gemesys', 'gridx', 'ororatech', 'getsafe', 'paretos-gmbh', 'reflex-aerospace-gmbh', 'secjur-gmbh', 'tado', 'topi', 'eurowings-digital'], ['jobs.sap.com', 'jobs.bmwgroup.com', 'jobs.volkswagen-group.com', 'jobs.zf.com', 'karriere.rewe-group.com', 'job.rohde-schwarz.com', 'jobs.adesso-group.com', 'jobs.gft.com', 'career.1and1.org', 'jobs.hensoldt.net', 'jobs.schaeffler.com', 'jobs.adidas-group.com', 'jobs.dlr.de', 'rec.telekom.com'], ['nvidia.wd5/NVIDIAExternalCareerSite', 'adobe.wd5/external_experienced', 'salesforce.wd12/External_Career_Site', 'cisco.wd5/Cisco_Careers', 'intel.wd1/External', 'paypal.wd1/jobs', 'visa.wd5/Visa', 'mastercard.wd1/CorporateCareers', 'workday.wd5/Workday', 'broadcom.wd1/External_Career', 'walmart.wd504/WalmartExternal', 'target.wd5/targetcareers', 'sec.wd3/Samsung_Careers', 'expedia.wd108/search', 'ebay.wd5/apply', 'ms.wd5/External', 'wf.wd1/WellsFargoJobs', 'db.wd3/DBWebsite', 'statestreet.wd1/Global', 'vanguard.wd5/vanguard_external', 'cohesity.wd5/Cohesity_Careers', 'paloaltonetworks.wd5/panwexternalcareers', 'crowdstrike.wd5/crowdstrikecareers', 'sprinklr.wd1/careers', 'postman.wd108/careers', 'browserstack.wd3/External', 'jiostar.wd102/JioStar', 'redhat.wd5/Jobs', 'zalando.wd3/ZalandoSiteWD', 'datev.wd3/Datev_Careers', 'onehealthineers.wd3/SHSJB', 'mercedesbenztechinnovation.wd3/MBTI_JOBPORTAL', 'zeissgroup.wd3/External', 'ag.wd3/Airbus', 'accenture.wd103/AccentureCareers', 'suse.wd3/Jobsatsuse']
_robots = {}

def get(url, body=None, head=None, n=30_000_000):
    h = {"User-Agent": UA, "Accept-Encoding": "gzip", **(head or {})}
    if body is not None: h["Content-Type"] = "application/json"; body = json.dumps(body).encode()
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h), timeout=30) as r:
            raw = r.read(n); raw = gzip.decompress(raw) if r.headers.get("Content-Encoding") == "gzip" else raw
            return r.status, raw, r.headers.get("ETag"), r.url, round(time.time() - t, 1)
    except urllib.error.HTTPError as e: return e.code, b"", None, url, round(time.time() - t, 1)
    except Exception as e: return type(e).__name__, b"", None, url, round(time.time() - t, 1)

def allowed(url):
    u = urlsplit(url); base = f"{u.scheme}://{u.netloc}"
    if base not in _robots:
        s, raw, *_ = get(base + "/robots.txt"); rules, on, last = [], False, ""
        if s in (401, 403): _robots[base] = None
        else:
            for x in raw.decode("utf-8", "replace").splitlines() if s == 200 else []:
                k, _, v = x.split("#")[0].partition(":"); k, v = k.strip().lower(), v.strip()
                if k == "user-agent": on = (on if last == "user-agent" else False) or v == "*"
                elif k in ("allow", "disallow") and on and v: rules.append((len(v), k == "allow", re.compile(re.escape(v).replace(r"\*", ".*").replace(r"\$", "$"))))
                last = k
            _robots[base] = rules
        time.sleep(1)
    if _robots[base] is None: return "refused"
    path = u.path + ("?" + u.query if u.query else ""); hit = [(n, a) for n, a, r in _robots[base] if r.match(path)]
    return max(hit)[1] if hit else True

def shape(v, d=0):
    if isinstance(v, dict): return "{" + ", ".join(f"{k}:{shape(x, d + 1)}" if d < 2 else k for k, x in list(v.items())[:45]) + "}"
    if isinstance(v, list): return f"[{len(v)}x " + (shape(v[0], d + 1) if v else "") + "]"
    return repr(v)[:50]

def say(*x): print(*x, flush=True)

def ask(name, url, find, body=None, head=None, show=True):
    ok = allowed(url)
    if ok is not True: return say(f"## {name}: robots.txt says no ({ok})")
    s, raw, tag, end, t = get(url, body, head)
    try: out = find(raw) if raw else "-"
    except Exception as e: out = f"{type(e).__name__} {raw[:150]!r}"
    say(f"## {name}: {s} {t}s {len(raw) // 1024}KB etag={bool(tag)} | {out}"); return raw

js = lambda f: lambda raw: f(json.loads(raw))
def first(jobs, title): return f"{len(jobs)} jobs, first: {title(jobs[0])[:70]!r} | {shape(jobs[0])}" if jobs else "0 jobs"
def rss(raw):
    root = ET.fromstring(raw); items = root.findall(".//item") or root.findall(".//{*}entry") or root.findall(".//job") or list(root)
    x = items[0]; return f"{len(items)} items | " + " | ".join(f"{e.tag.split('}')[-1]}={(e.text or '').strip()[:90]!r}({len(e.text or '')})" for e in list(x)[:25])

def personio():
    for slug in PERS:
        for land in ("de", "com"):
            url = f"https://{slug}.jobs.personio.{land}/xml?language=en"; s, raw, tag, end, t = get(url); time.sleep(2)
            try: rows = ET.fromstring(raw).findall("position") if raw else []
            except ET.ParseError: rows = []
            if rows: break
        say(f"## personio {slug}.{land}: {s} {t}s {len(raw) // 1024}KB etag={bool(tag)} jobs {len(rows)} | {(rows[0].findtext('subcompany') if rows else '')} | {(rows[0].findtext('office') if rows else '')} | {(rows[0].findtext('name') if rows else '')}")
        if slug == PERS[0] and rows: say("   ", [(e.tag, (e.text or "").strip()[:40]) for e in rows[0].iter()][:40]); say("    robots:", allowed(url), allowed(f"https://{slug}.jobs.personio.{land}/job/1?language=en"))

def amazon():
    for c in ("DEU", "IND"):
        ask("amazon " + c, f"https://www.amazon.jobs/en/search.json?normalized_country_code[]={c}&category[]=software-development&base_query=&loc_query=&sort=recent&result_limit=100&offset=0", js(lambda d: f"hits {d.get('hits')} " + first(d["jobs"], lambda j: j["title"]))); time.sleep(3)

def oracle():
    for name, host, site in (("Oracle", "eeho.fa.us2.oraclecloud.com", "CX_45001"), ("Uber", "iaziqy.fa.ocs.oraclecloud.com", "UberCareers"), ("JPMorgan", "jpmc.fa.oraclecloud.com", "CX_1001"), ("American Express", "egug.fa.us2.oraclecloud.com", "CX_1"), ("Dell", "enterpriseplatform.dell.com", "CX_1001")):
        b = f"https://{host}/hcmRestApi/resources/latest/"; q = b + "recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations,flexFieldsFacet.values&finder=findReqs;siteNumber=" + site
        def facets(raw):
            d = json.loads(raw)["items"][0]; ids[:] = [(x["Name"], x["Id"], x["TotalCount"]) for x in d.get("locationsFacet") or [] if x["Name"] in ("India", "Germany")]; return f"total {d.get('TotalJobsCount')} {ids}"
        ids = []; ask(name + " facets", q + ",facetsList=LOCATIONS,limit=1", facets); time.sleep(2)
        one = []
        def rows(raw): d = json.loads(raw)["items"][0]; one[:] = [d["requisitionList"][0]["Id"]] if d.get("requisitionList") else []; return f"total {d.get('TotalJobsCount')} " + first(d["requisitionList"], lambda j: j["Title"])
        f = f",selectedLocationsFacet={ids[0][1]}" if ids else ""
        ask(name + " list", q + f",limit=100,offset=0,sortBy=POSTING_DATES_DESC{f}", rows); time.sleep(2)
        if one: ask(name + " text", b + f'recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder=ById;Id="{one[0]}",siteNumber={site}', js(lambda d: shape({k: v for k, v in d["items"][0].items() if v})[:900])); time.sleep(2)

def eightfold():
    for host, dom in (("apply.careers.microsoft.com", "microsoft.com"), ("jobs.nvidia.com", "nvidia.com"), ("careers.qualcomm.com", "qualcomm.com"), ("jobs.infineon.com", "infineon.com"), ("paypal.eightfold.ai", "paypal.com"), ("morganstanley.eightfold.ai", "morganstanley.com"), ("explore.jobs.netflix.net", "netflix.com")):
        one = []
        def rows(raw):
            d = json.loads(raw); d = d.get("data") or d; one[:] = [d["positions"][0]["id"]] if d["positions"] else []; return f"count {d.get('count')} " + first(d["positions"], lambda j: j["name"])
        path = f"/api/apply/v2/jobs?domain={dom}&location=India&start=0&num=10&sort_by=timestamp" if "netflix" in host else f"/api/pcsx/search?domain={dom}&query=&location=India&start=0&sort_by=timestamp"
        ask("eightfold " + dom, f"https://{host}{path}", rows); time.sleep(3)
        if one: ask("eightfold text " + dom, f"https://{host}/api/apply/v2/jobs/{one[0]}?domain={dom}" if "netflix" in host else f"https://{host}/api/pcsx/position_details?position_id={one[0]}&domain={dom}&hl=en", js(lambda d: shape(d.get("data") or d)[:700])); time.sleep(3)

def feeds():
    for h in SF: ask("successfactors " + h, f"https://{h}/googlefeed.xml", rss); time.sleep(1)

def own():
    x = lambda d: shape(d)[:700]
    ask("google feed", "https://www.google.com/about/careers/applications/jobs/feed.xml", rss); time.sleep(2)
    ask("ibm", "https://www-api.ibm.com/search/api/v2", js(x), {"appId": "careers", "scopes": ["careers2"], "query": {"bool": {"must": []}}, "post_filter": {"term": {"field_keyword_05": "India"}}, "size": 30, "from": 0, "sort": [{"dcdate": "desc"}, {"_score": "desc"}], "lang": "zz", "localeSelector": {}, "sm": {"query": "", "lang": "zz"}, "_source": ["title", "url", "description", "dcdate", "field_keyword_05", "field_keyword_19"]}, {"Origin": "https://www.ibm.com"})
    ask("atlassian", "https://www.atlassian.com/endpoint/careers/listings", js(lambda d: first(d if isinstance(d, list) else d.get("listings", []), lambda j: j["title"])))
    for n, u in (("servicenow", "https://careers.servicenow.com/jobs/xml/?rss=true"), ("nutanix", "https://careers.nutanix.com/en/jobs/xml/?rss=true"), ("germantechjobs", "https://germantechjobs.de/rss")): ask(n, u, rss)
    for n, u in (("amd", "https://careers.amd.com/api/jobs?page=1&limit=100&country=India"), ("booking", "https://jobs.booking.com/api/jobs?page=1&limit=100"), ("zerodha", "https://careers.zerodha.com/api/jobs"), ("juspay", "https://joinus.juspay.in/api/careerJobOpening?limit=1000"), ("makemytrip", "https://careers.makemytrip.com/api/jobs"), ("sharechat", "https://sharechat.com/api/careersList?limit=100")): ask(n, u, js(x))
    ask("goldman", "https://api-higher.gs.com/gateway/api/v1/graphql", js(x), {"operationName": "GetRoles", "variables": {"searchQueryInput": {"page": {"pageSize": 50, "pageNumber": 0}, "sort": {"sortStrategy": "POSTED_DATE", "sortOrder": "DESC"}, "experiences": ["PROFESSIONAL", "EARLY_CAREER"], "filters": [], "searchTerm": ""}}, "query": "query GetRoles($searchQueryInput: RoleSearchQueryInput!) { roleSearch(searchQueryInput: $searchQueryInput) { totalCount page { hasNext } items { jobTitle locations { city country } lastPostedDate externalSource { sourceId } } } }"})
    ask("apple", "https://jobs.apple.com/api/v1/search", js(x), {"query": "", "filters": {"locations": ["postLocation-INDC"]}, "page": 1, "locale": "en-in", "sort": "newest", "format": {"longDate": "MMMM D, YYYY", "mediumDate": "MMM D, YYYY"}}); time.sleep(2)
    ask("apple page", "https://jobs.apple.com/en-in/search?location=india-INDC&sort=newest", lambda raw: f"hydration {b'__staticRouterHydrationData' in raw}")

def workday():
    bad = 0
    for w in WD[:12]:
        host, _, site = w.partition("/"); ten = host.split(".")[0]
        if bad >= 5: return say("workday: stopped after 5 refusals")
        raw = ask("workday " + w, f"https://{host}.myworkdayjobs.com/wday/cxs/{ten}/{site}/jobs", js(lambda d: f"total {d.get('total')} " + first(d["jobPostings"], lambda j: j.get("title", ""))), {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": ""}); bad += not raw; time.sleep(1.5)

def others():
    ask("recruitee bonial", "https://bonial.recruitee.com/api/offers/", js(lambda d: first(d["offers"], lambda j: j["title"]))); ask("recruitee inovex", "https://inovex.recruitee.com/api/offers/", js(lambda d: f"{len(d['offers'])} jobs"))
    ask("teamtailor iqm", "https://iqm.teamtailor.com/jobs.rss", rss); ask("teamtailor teamviewer", "https://teamviewer.teamtailor.com/jobs.rss", rss)
    ask("workable joinbeam", "https://apply.workable.com/api/v1/widget/accounts/joinbeam?details=true", js(lambda d: first(d["jobs"], lambda j: j["title"])))
    for t in ("vwgds", "unzer", "pnlfin", "innogames"): ask("lever eu " + t, f"https://api.eu.lever.co/v0/postings/{t}?mode=json", js(lambda d: f"{len(d)} jobs, {d[0]['text'] if d else ''}")); time.sleep(1)

def links():
    for b in "nebius databricks mongodb sentinellabs okta helsing trivago sumup flix rubrik jfrog spryker tripactions coinbase wizinc highradius digitalocean98 payoneer pubmatic".split():
        s, raw, *_ = get(f"https://boards-api.greenhouse.io/v1/boards/{b}/jobs"); time.sleep(1)
        jobs = json.loads(raw)["jobs"] if raw else []
        if not jobs: say("link", b, s, "no jobs"); continue
        j = max(jobs, key=lambda j: j.get("first_published") or ""); key = re.sub(r"\W+", " ", html.unescape(j["title"])).strip().lower(); has = lambda raw: key in re.sub(r"\W+", " ", html.unescape(raw.decode("utf-8", "replace"))).lower()
        out = []
        for u in (j["absolute_url"], f"https://job-boards.greenhouse.io/embed/job_app?for={b}&token={j['id']}"):
            ok = allowed(u)
            if ok is not True: out.append(f"robots {ok}"); continue
            s, raw, _, end, t = get(u); out.append(f"{s} title={has(raw)} form={b'first_name' in raw} end={urlsplit(end).netloc}{urlsplit(end).path[:50]}"); time.sleep(1)
        say("link", b, "| own site:", out[0], "| greenhouse:", out[1])

with concurrent.futures.ThreadPoolExecutor(12) as pool:
    for f in [pool.submit(f) for f in (personio, amazon, oracle, eightfold, feeds, own, workday, others, links)]:
        try: f.result()
        except Exception as e: say("PART STOPPED", type(e).__name__, str(e)[:200])
