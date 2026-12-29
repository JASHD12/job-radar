"""Readers for more job systems and for company sites with an open list. sources.py uses them.
XML or JSON in one file: Personio pe, feeds xf, Recruitee rc, Workable wk, Lever in Europe le. In pages: Workday wd, Oracle or, Eightfold ef, Amazon am, Apple ap. Job pages named in a sitemap: sm."""
import datetime, email.utils, hashlib, itertools, json, pathlib, re, time, xml.etree.ElementTree as ET
from urllib.parse import quote, unquote, urlencode, urlsplit
from . import core, sources

LANDS = {"de": "Germany", "in": "India"}
FEEDS = {"google": "https://www.google.com/about/careers/applications/jobs/feed.xml", "servicenow": "https://careers.servicenow.com/jobs/xml/?rss=true",
         "nutanix": "https://careers.nutanix.com/en/jobs/xml/?rss=true", "sap": "https://jobs.sap.com/jobs/xml/?rss=true", "jnj": "https://careers.jnj.com/jobs/xml/?rss=true",
         **{t: f"https://{t}.teamtailor.com/jobs.rss" for t in ("teamviewer", "iqm", "blocks", "heydata", "mangopay", "paysend", "spacelift", "stillfrontgroup", "viragames", "volue", "73strings", "atlasconsolidatedpteltd",
                                                                       "elsa")},
         **{t: f"https://{host}/googlefeed.xml" for t, host in {"bmw": "jobs.bmwgroup.com", "volkswagen": "jobs.volkswagen-group.com", "zf": "jobs.zf.com", "rohde-schwarz": "job.rohde-schwarz.com",
            "adesso": "jobs.adesso-group.com", "gft": "jobs.gft.com", "1und1": "career.1and1.org", "hensoldt": "jobs.hensoldt.net", "schaeffler": "jobs.schaeffler.com",
            "adidas": "jobs.adidas-group.com", "dlr": "jobs.dlr.de", "basf": "basf.jobs", "boehringer": "jobs.boehringer-ingelheim.com", "rwe": "jobs.rwe.com",
            "netapp": "jobs.netapp.com", "providence": "careers.providence.in", "nomura": "careers.nomura.com", "payu": "careers.payu.in", "mahindra": "jobs.mahindracareers.com",
            "heromotocorp": "jobs.heromotocorp.com", "exxonmobil": "jobs.exxonmobil.com", "volvo": "jobs.volvogroup.com", "colt": "joblistings.colt.net", "dynatrace": "apply.careers.dynatrace.com",
            "idemia": "careers.idemia.com", "bt": "jobs.bt.com", "ametek": "jobs.ametek.com", "swissre": "careers.swissre.com", "responsive": "careers.responsive.io",
            "vodafoneidea": "careers.vodafoneidea.com", "tatamotors": "careers.tatamotors.com", "reckitt": "careers.reckitt.com", "novonordisk": "careers.novonordisk.com", "danfoss": "jobs.danfoss.com",
            "knorr-bremse": "careers.knorr-bremse.com", "dolby": "careers.dolby.com", "anz": "careers.anz.com", "worldline": "jobs.worldline.com", "hexagon": "careers.hexagon.com", "nec": "careers.nec.com"}.items()}}
# Only companies whose cluster answers. wd1, wd3, wd5 and wd504 refused four searches in a row (429, December 22, 2026): left alone
WORKDAY = dict(x.split("=") for x in """salesforce=salesforce.wd12/External_Career_Site expedia=expedia.wd108/search postman=postman.wd108/careers jiostar=jiostar.wd102/JioStar""".split())
SITEMAPS = {"aboutyou": ("https://corporate.aboutyou.de/__sitemap__/en.xml", "/en/career/jobs/")}
# Career sites that name every job in their sitemap, with title and place in the address: company -> host, or (host, domain) for the sites of Eightfold
PORTALS = {"synopsys": "careers.synopsys.com", "citi": "jobs.citi.com", "amgen": "careers.amgen.com", "arm": "careers.arm.com", "optum": "careers.unitedhealthgroup.com",
           "paloaltonetworks": "jobs.paloaltonetworks.com", "cargill": "careers.cargill.com", "barclays": "search.jobs.barclays", "moodys": "careers.moodys.com", "comcast": "jobs.comcast.com",
           "veeam": "careers.veeam.com", "blackrock": "careers.blackrock.com", "chevron": "careers.chevron.com", "parexel": "jobs.parexel.com", "intuit": "jobs.intuit.com", "sanofi": "jobs.sanofi.com",
           "bd": "jobs.bd.com", "questdiagnostics": "careers.questdiagnostics.com", "carrier": "jobs.carrier.com", "astrazeneca": "careers.astrazeneca.com", "baxter": "jobs.baxter.com",
           "capitalone": "www.capitalonecareers.com", "boeing": "jobs.boeing.com", "schwab": "www.schwabjobs.com", "ikea": "jobs.ikea.com",
           "qualcomm": ("careers.qualcomm.com", "qualcomm.com"), "micron": ("careers.micron.com", "micron.com"), "vodafone": ("jobs.vodafone.com", "vodafone.com"), "slb": ("apply.slb.com", "slb.com"),
           "kraftheinz": ("jobs.kraftheinz.com", "kraftheinz.com"), "trinet": ("jobs.trinet.com", "trinet.com"), "ralliant": ("ralliant.eightfold.ai", "ralliant.com"),
           "whirlpool": ("jobs.whirlpool.com", "whirlpool.com"), "icon": "careers.iconplc.com", "att": "www.att.jobs",
           "unilever": "careers.unilever.com", "munichre": "careers.munichre.com", "ing": "careers.ing.com"}
# Sites whose addresses name only the title, /global/en/job/R123/Data-Engineer. The place stands on the page, so the page of every fitting title is opened, once
TITLED = {"mastercard": "careers.mastercard.com", "cisco": "careers.cisco.com", "hpe": "careers.hpe.com", "gehealthcare": "careers.gehealthcare.com", "geaerospace": "careers.geaerospace.com",
          "philips": "www.careers.philips.com", "abbott": "www.jobs.abbott", "thermofisher": "jobs.thermofisher.com", "danaher": "jobs.danaher.com", "gsk": "jobs.gsk.com", "msd": "jobs.merck.com",
          "roche": "careers.roche.com", "allianz": "careers.allianz.com", "merckgroup": "careers.emdgroup.com", "dhl": "careers.dhl.com", "statestreet": "careers.statestreet.com",
          "pg": "www.pgcareers.com", "mars": "careers.mars.com", "wbd": "careers.wbd.com", "adobe": "careers.adobe.com", "fis": "careers.fisglobal.com", "fiserv": "careers.fiserv.com",
          "trane": "careers.tranetechnologies.com", "ups": "www.jobs-ups.com", "cigna": "jobs.thecignagroup.com", "marsh": "careers.marsh.com", "ecolab": "jobs.ecolab.com", "dupont": "careers.dupont.com",
          "zimmerbiomet": "careers.zimmerbiomet.com", "ebay": "jobs.ebayinc.com"}
ORACLE = {"oracle": ("eeho.fa.us2.oraclecloud.com", "CX_45001"), "uber": ("iaziqy.fa.ocs.oraclecloud.com", "UberCareers"),
          "amex": ("egug.fa.us2.oraclecloud.com", "CX_1"), "dell": ("enterpriseplatform.dell.com", "CX_1001"),
          "goldmansachs": ("hdpc.fa.us2.oraclecloud.com", "LateralHiring"), "honeywell": ("ibqbjb.fa.ocs.oraclecloud.com", "Honeywell"), "honeywell-aerospace": ("icfcjb.fa.ocs.oraclecloud.com", "Aerospace"),
          "emerson": ("hdjq.fa.us2.oraclecloud.com", "CX_1"), "akamai": ("fa-extu-saasfaprod1.fa.ocs.oraclecloud.com", "CX_1"), "nokia": ("fa-evmr-saasfaprod1.fa.ocs.oraclecloud.com", "CX_1"),
          "ti": ("edbz.fa.us2.oraclecloud.com", "CX"), "vertiv": ("egup.fa.us2.oraclecloud.com", "CX"), "bny": ("eofe.fa.us2.oraclecloud.com", "CX_1001"), "jefferies": ("hdid.fa.us2.oraclecloud.com", "CX_1"),
          "dtcc": ("ebxr.fa.us2.oraclecloud.com", "CX_1"), "ibs": ("fa-etbm-saasfaprod1.fa.ocs.oraclecloud.com", "jobsearch"), "cummins": ("fa-espx-saasfaprod1.fa.ocs.oraclecloud.com", "CX_1"),
          "fortive": ("ejta.fa.us6.oraclecloud.com", "CX_2001"), "pearson": ("hccz.fa.em3.oraclecloud.com", "CX_2"), "kroll": ("hcxs.fa.us2.oraclecloud.com", "CX_1"),
          "ulsolutions": ("fa-eups-saasfaprod1.fa.ocs.oraclecloud.com", "ULSolutionsCareers"), "harmonic": ("egmn.fa.us2.oraclecloud.com", "CX_1"), "diebold": ("eeug.fa.us6.oraclecloud.com", "CX"),
          "onsemi": ("hctz.fa.us2.oraclecloud.com", "CX_1001"), "tejas": ("iablcp.fa.ocs.oraclecloud.com", "TejasNetworks")}
EIGHTFOLD = {"infineon": ("jobs.infineon.com", "infineon.com"), "morganstanley": ("morganstanley.eightfold.ai", "morganstanley.com"),
             "nvidia": ("jobs.nvidia.com", "nvidia.com"), "paypal": ("paypal.eightfold.ai", "paypal.com"),
             "eaton": ("eaton.eightfold.ai", "eaton.com"), "appliedmaterials": ("appliedmaterials.eightfold.ai", "appliedmaterials.com"),
             "ericsson": ("jobs.ericsson.com", "ericsson.com"), "ukg": ("apply.ukg.com", "ukg.com"), "hp": ("hp.eightfold.ai", "hp.com"), "globalfoundries": ("globalfoundries.eightfold.ai", "globalfoundries.com"),
             "dexcom": ("dexcom.eightfold.ai", "dexcom.com")}
AMAZON = "https://www.amazon.jobs"
APPLE = "https://jobs.apple.com"


class Cut(Exception):
    """The time of this search is over. The next search reads the list first."""


def day(value):
    """Any date of a feed -> 2026-12-22, or "" """
    value = str(value or "").strip()
    if re.match(r"\d{4}-\d\d-\d\d", value):
        return value[:10]
    try:
        return email.utils.parsedate_to_datetime(value).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return ""


def before(days):
    return str(datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=days))


def spots(pairs, land=""):
    """[(place, country)] -> "Berlin, Germany ; Pune, India", places in the country that was asked for first: the page shows the first one."""
    out = [", ".join(dict.fromkeys(x for x in (city, core.COUNTRY.get(str(c).lower(), c)) if x)) for city, c in pairs]
    return " ; ".join(sorted(dict.fromkeys(x for x in out if x), key=lambda x: LANDS.get(land, "-") not in x))


# ---- the whole list in one file ----
def addresses(system, b):
    return {"pe": [f"https://{b}.jobs.personio.de/xml?language={x}" for x in ("en", "de")], "xf": [FEEDS.get(b)], "rc": [f"https://{b}.recruitee.com/api/offers/"],
            "wk": [f"https://apply.workable.com/api/v1/widget/accounts/{b}?details=true"], "le": [f"https://api.eu.lever.co/v0/postings/{b}?mode=json"]}[system]


def personio(b, english, german):
    """An ad that exists only in German has no text in the English file."""
    texts = lambda x: "\n".join(f"{d.findtext('name') or ''}\n{d.findtext('value') or ''}" for d in x.iterfind("jobDescriptions/jobDescription")).strip()
    other = {x.findtext("id"): x for x in ET.fromstring(german).iterfind("position")}
    for x in ET.fromstring(english).iterfind("position"):
        i = x.findtext("id") or ""
        lang = "en" if texts(x) or i not in other else "de"
        ad = x if lang == "en" else other[i]
        where = [x.findtext("office") or ""] + [o.text or "" for o in x.iterfind("additionalOffices/office")]
        kind = " ".join([x.findtext("employmentType") or "", "part-time" if x.findtext("schedule") == "part-time" else ""]).replace("_", " ")
        yield sources.Job("pe", b, i, b, ad.findtext("name") or "", " ; ".join(where), "", day(x.findtext("createdAt")), f"https://{b}.jobs.personio.de/job/{i}?language={lang}", texts(ad), kind)


def feed(b, raw):
    """Feeds that companies write for job search engines. Their fields have nearly the same names everywhere."""
    local = lambda e: e.tag.rpartition("}")[2].lower()
    root = ET.fromstring(raw)
    for item in next((x for x in ([e for e in root.iter() if local(e) == name] for name in ("item", "entry", "job")) if x), list(root)):
        t = {local(e): (e.text or "").strip() for e in item}
        get = lambda *names: next((t[n] for n in names if t.get(n)), "")
        title, land = core.html.unescape(get("title")), ""
        places = [{local(e): e.text or "" for e in x} for x in item.iter() if local(x) == "location" and len(x)]
        if places:
            where = spots([(x.get("city") or x.get("name"), x.get("country")) for x in places])
        elif t.get("location"):                                  # SuccessFactors: "München, BY, DE, 80809", and the same again behind the title
            parts = [x.strip() for x in t["location"].split(",")]
            code = next((x for x in reversed(parts[1:]) if re.fullmatch("[A-Z]{2}", x)), "").lower()
            if code and code not in core.COUNTRY:
                continue
            title, land, where = title.removesuffix(f"({t['location']})").strip(), code, f"{parts[0]}, {core.COUNTRY[code]}" if code else t["location"]
        else:
            where = spots([(get("city"), get("country"))])
        yield sources.Job("xf", b, get("jobid", "id", "requisitionid", "guid"), b, title, where, land, day(get("published", "date", "pubdate")), get("url", "link"), get("description"), get("jobtype"))


def recruitee(b, data):
    for j in data["offers"]:
        where = spots([(x.get("city"), x.get("country_code") or x.get("country")) for x in j.get("locations") or []] or [(j.get("city"), j.get("country"))])
        link = j["careers_url"]
        if j.get("slug") and not (urlsplit(link).hostname or "").endswith("recruitee.com"):
            link = f"https://{b}.recruitee.com/o/{j['slug']}"    # some own sites of companies do not know their jobs any more, this address does
        yield sources.Job("rc", b, str(j["id"]), b, j["title"], where, "", day(j.get("published_at") or j.get("created_at")), link,
                          f"{j.get('description') or ''}\n<h3>Requirements</h3>\n{j.get('requirements') or ''}", (j.get("employment_type_code") or "").replace("_", " "))


def workable(b, data):
    for j in data["jobs"]:
        where = spots([(x.get("city"), x.get("countryCode") or x.get("country")) for x in j.get("locations") or []] or [(j.get("city"), j.get("country"))])
        yield sources.Job("wk", b, j["shortcode"], b, j["title"], where, "", day(j.get("published_on")), j["url"], j.get("description") or "", j.get("employment_type") or "")


def lever(b, data):
    return (j._replace(system="le") for j in sources.lever(b, data))


# ---- lists in pages, the newest job first: get(start) -> jobs, number of rows, number of all rows ----
def turn(get, known, stop):
    """-> (jobs, complete?). Goes on until the end, or until a page ends with a known job or an old one."""
    jobs, start, total = [], 0, 1
    while start < total:
        if time.time() > stop:
            if start:
                return jobs, False                               # the newest part is better than nothing
            raise Cut
        page, rows, n = get(start)
        total = max(total, n) if start else n                    # Workday gives the number only once, arbeitnow.com says only that there is one more page
        jobs, start = jobs + page, start + rows
        if not rows or known and page and (page[-1].id in known or "" < page[-1].date < before(3)):
            break
    return jobs, start >= 0.97 * total                           # Oracle counts a few jobs that it does not show


def amazon(b):
    def one(code, land):
        def get(start):
            url = (f"{AMAZON}/en/search.json?normalized_country_code[]={code}&category[]=software-development&category[]=machine-learning-science&category[]=data-science"
                   f"&base_query=&loc_query=&sort=recent&result_limit=100&offset={start}")
            data = sources.call("am", url)[0]
            jobs = []
            for j in data["jobs"]:
                every = [json.loads(x) for x in j.get("locations") or [] if isinstance(x, str) and x.startswith("{")]
                where = spots([(x.get("city") or x.get("normalizedCityName") or str(x.get("normalizedLocation") or "").split(",")[0], x.get("normalizedCountryCode") or x.get("countryIso2a")) for x in every]
                              or [(j.get("city"), j.get("country_code"))], land)
                text = f"{j.get('description') or ''}\nBasic qualifications\n{j.get('basic_qualifications') or ''}\nPreferred qualifications\n{j.get('preferred_qualifications') or ''}"
                jobs.append(sources.Job("am", b, str(j["id_icims"]), b, j["title"], where, land, posted(j.get("posted_date")), AMAZON + j["job_path"], text,
                                        "intern" if j.get("is_intern") else j.get("job_schedule_type") or ""))
            return jobs, len(data["jobs"]), data["hits"]
        return get
    return [one("DEU", "de"), one("IND", "in"), one("&normalized_country_code[]=".join("GBR IRL POL LUX ESP ROU NLD CHE FRA ITA SWE AUT PRT CZE ARE BEL DNK FIN EST".split()), "")]


def posted(text):
    """December 22, 2026"""
    try:
        return datetime.datetime.strptime(" ".join(str(text).split()), "%B %d, %Y").strftime("%Y-%m-%d")
    except ValueError:
        return ""


def oracle(b):
    host, site = ORACLE[b]
    ask = lambda more: sources.call("or", f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations,flexFieldsFacet.values"
                                          f"&finder=findReqs;siteNumber={site},{more}")[0]["items"][0]
    lands = lambda j: str(j.get("PrimaryLocationCountry") or "").lower()

    def get(start, facet=""):
        data = ask(f"limit=200,offset={start},sortBy=POSTING_DATES_DESC{facet}")
        rows = data.get("requisitionList") or []
        return [sources.Job("or", b, str(j["Id"]), b, j["Title"], spots([(x, "") for x in [j.get("PrimaryLocation")] + [y.get("Name") for y in j.get("secondaryLocations") or []]]),
                            lands(j) if lands(j) in core.COUNTRY else "", day(j.get("PostedDate")), f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{j['Id']}", None, "") for j in rows], len(rows), data["TotalJobsCount"]
    countries = [x["Id"] for x in ask("facetsList=LOCATIONS,limit=1").get("locationsFacet") or [] if x.get("Name") in LANDS.values()]
    return [lambda start, n=n: get(start, f",selectedLocationsFacet={n}") for n in countries] or [get]            # Uber has no filter for a country: the whole list


def eightfold(b):
    """One board per country, "infineon-de": ten jobs a page and slow, so two countries together take too long."""
    company, _, land = b.rpartition("-")
    host, domain = EIGHTFOLD[company]

    def get(start):
        data = sources.call("ef", f"https://{host}/api/pcsx/search?domain={domain}&query=&location={LANDS[land]}&start={start}&sort_by=timestamp")[0]["data"]
        jobs = []
        for j in data["positions"]:
            lands = {x.rpartition(",")[2].strip().lower() for x in j.get("standardizedLocations") or []}
            jobs.append(sources.Job("ef", b, str(j["id"]), company, j["name"], spots([(x, "") for x in j.get("locations") or []], land), land if land in lands else "",
                                    time.strftime("%Y-%m-%d", time.gmtime(j.get("postedTs") or 0)), f"https://{host}/careers/job/{j['id']}", None))
        return jobs, len(jobs), data["count"]
    return [get]


def workday(b):
    place, _, site = WORKDAY[b].partition("/")
    host, api = f"https://{place}.myworkdayjobs.com", f"https://{place}.myworkdayjobs.com/wday/cxs/{place.split('.')[0]}/{site}"
    ask = lambda start=0, **facets: sources.call("wd", api + "/jobs", body={"appliedFacets": facets, "limit": 20, "offset": start, "searchText": ""})[0]

    def values(x, facet=""):
        """All places of the filters: (filter, name, number)."""
        for y in x:
            name = y.get("facetParameter") or facet
            if y.get("id") and re.search("(?i)location|country|land", name):
                yield name, str(y.get("descriptor")).strip(), y["id"]
            yield from values(y.get("values") or [], name)

    def one(land, facet, numbers):
        def get(start):
            data, jobs = ask(start, **{facet: numbers}), []
            if not start and (data.get("total") or 0) >= 2000:
                raise ValueError("Workday shows only 2000 jobs of a list")
            for j in data["jobPostings"]:
                if j.get("title") and j.get("externalPath"):
                    where, days = j.get("locationsText") or "", re.search(r"(\d+)(\+?) Days? Ago", j.get("postedOn") or "")
                    where = f"{LANDS[land]} ({where})" if re.match(r"\d+ Locations?$", where) or not where else where
                    ago = int(days[1]) + bool(days[2]) if days else 1 if "Yesterday" in (j.get("postedOn") or "") else 0
                    jobs.append(sources.Job("wd", b, re.sub(r"[^\w.-]", "-", j["externalPath"].rpartition("_")[2])[-100:], b, j["title"], where, land, before(ago), f"{host}/{site}{j['externalPath']}", None))
            return jobs, len(data["jobPostings"]), data.get("total") or 0
        return get
    places, lists = list(values(ask().get("facets") or [])), []
    if not places:
        raise LookupError("no filter for places")
    for land, name in LANDS.items():                             # the filter has another name at every company, and some have only cities
        hits = [x for x in places if x[1] == name][:1] or [x for x in places if core.place(x[1]) == land.upper() and not re.search(r"\b(USA?|United States)\b", x[1])]        # Berlin in Maryland
        for facet in dict.fromkeys(x[0] for x in hits):
            lists.append(one(land, facet, list(dict.fromkeys(x[2] for x in hits if x[0] == facet))))
    return lists


def apple(b):
    def one(land):
        def get(start):
            data = sources.call("ap", APPLE + "/api/v1/search", body={"query": "", "filters": {"locations": [{"de": "postLocation-DEUC", "in": "postLocation-INDC"}[land]]}, "page": start // 20 + 1, "locale": "en-in",
                                                                     "sort": "newest", "format": {"longDate": "MMMM D, YYYY", "mediumDate": "MMM D, YYYY"}})[0]["res"]
            return [sources.Job("ap", b, str(j["id"]), b, j["postingTitle"], spots([(x.get("name"), x.get("countryName")) for x in j.get("locations") or []], land), land, day(j.get("postDateInGMT")),
                                f"{APPLE}/en-in/details/{j['id']}/{j.get('transformedPostingTitle') or 'job'}", None)
                    for j in data["searchResults"] if not str(j["id"]).startswith("PIPE")], len(data["searchResults"]), data["totalRecords"]
        return get
    return [one("de"), one("in")]


def sitemap(b):
    """A company site that names every job page in its sitemap. Title and place stand in the address, the text on the page. All dates there are the day of the reading: not used."""
    if b in PORTALS or b in TITLED:
        return [lambda start: (portal if b in PORTALS else titled)(b)]
    url, path = SITEMAPS[b]

    def get(start):
        jobs = []
        for link in re.findall(rf"<loc>\s*(https://[^<\s]*{re.escape(path)}[^<\s]+)", sources.call("sm", url, raw=True)[0].decode("utf-8", "replace")):
            title, _, where = link.rpartition("/")[2].removeprefix("about-you-se-co-kg-").partition("-all-genders")
            title = " ".join(w.upper() if w in ("ai", "ml", "qa", "it", "sap", "erp", "crm", "b2b") else w.capitalize() for w in title.split("-"))
            jobs.append(sources.Job("sm", b, short(link), b, title, where.replace("-", " ").strip().title().replace(" Or ", " or "), "", "", link, None))
        return jobs, len(jobs), len(jobs)
    return [get]


def web(link):
    """A sitemap may contain letters like \u00e9 and \u00ae, an address may not."""
    return quote(link, safe=":/?=&%+,;@()!'~")


def titled(b):
    """The jobs of a site in TITLED, without a place. Its sitemap often only names the files with the jobs."""
    top, jobs, some = f"https://{TITLED[b]}/sitemap.xml", {}, 0
    links = lambda url: [core.html.unescape(x) for x in re.findall(r"<loc>\s*(https://[^<\s]+)", sources.call("sm", web(url), raw=True)[0].decode("utf-8", "replace"))]
    host = lambda url: urlsplit(url).hostname
    first = links(top)
    files = [x for x in first if re.search(r"/sitemap\d*\.xml$", x) and host(x) == host(top)]
    for link in first + [y for x in files[:30] for y in links(x)]:                                         # one file that fails stops all: a part of the list would close jobs
        m = re.search(r"^/(?P<land>[a-z]+)/(?P<talk>[a-z]{2})/job/(?P<id>[\w.-]+)/(?P<title>[^/]+)/?$", unquote(urlsplit(link).path))
        if not m or host(link) != host(top):
            continue
        some += 1
        if m["id"] not in jobs or m["talk"] == "en":
            jobs[m["id"]] = sources.Job("sm", b, m["id"], b, re.sub(r"[-_\s]+", " ", m["title"]).strip(), "", "", "", web(link), None)
    if not some:
        raise LookupError("no jobs in the sitemap")
    return list(jobs.values()), len(jobs), len(jobs)


def on_page(j):
    """Do place, date and real title of this job stand only on its page?"""
    return j.system == "sm" and (j.board in PORTALS or j.board in TITLED)


def portal(b):
    """The jobs of a site in PORTALS, in the places we look at. Addresses: /job/bengaluru/staff-engineer/44408/105003917776 or /careers/job/446722765024-staff-engineer-bangalore-india?domain=..."""
    host, domain = PORTALS[b] if isinstance(PORTALS[b], tuple) else (PORTALS[b], "")
    raw = sources.call("sm", f"https://{host}/careers/sitemap.xml?domain={domain}" if domain else f"https://{host}/sitemap.xml", raw=True)[0].decode("utf-8", "replace")
    links = [core.html.unescape(x) for x in re.findall(r"<loc>\s*(https://[^<\s]+)", raw)]
    jobs, some = {}, 0
    for link in links:
        path = unquote(urlsplit(link).path)
        m = re.search(r"/careers/job/(?P<id>\d+)-(?P<title>[^/]+)$" if domain else r"/job/(?P<place>[^/]+)/(?P<title>[^/]+)/\d+/(?P<id>\d+)/?$", path)
        if not m or urlsplit(link).hostname != host:
            continue
        some += 1
        title = re.sub(r"[-_\s]+", " ", m["title"]).strip()
        where = title if domain else m["place"].replace("-", " ")
        if not core.place(where) or m["id"] in jobs and "/en/" not in path:
            continue
        jobs[m["id"]] = sources.Job("sm", b, m["id"], b, title[:1].upper() + title[1:], where if domain else where.title(), "", "", web(link), None)
    if not some:
        raise LookupError("no jobs in the sitemap")              # another kind of file: never a reason to close all jobs
    return list(jobs.values()), len(jobs), len(jobs)


def advert(j):
    """The page of a job of portal() or titled() -> (the job with its real title, place and date, text). None as job: it is closed or in no place we look at."""
    try:
        page = sources.call("sm", j.url, raw=True)[0].decode("utf-8", "replace")
    except sources.urllib.error.HTTPError as e:
        if e.code in (404, 410):                                 # some sitemaps name jobs for days after they are closed
            return None, ""
        raise
    found = []
    for x in re.findall(r"(?s)<script[^>]*ld\+json[^>]*>(.*?)</script>", page):
        if "JobPosting" in x:
            x = json.loads(x, strict=False)
            found += [y for y in (x if isinstance(x, list) else x.get("@graph") or [x]) if isinstance(y, dict) and y.get("@type") == "JobPosting" and y.get("description")]
    ad, spots_ = found[0], []                                    # no such block: an error, and the job is tried again
    places = ad.get("jobLocation") or []
    for x in places if isinstance(places, list) else [places]:
        a = (x.get("address") if isinstance(x, dict) else None) or {}
        land = a.get("addressCountry") if isinstance(a, dict) else ""
        if isinstance(a, dict):
            town = str(a.get("addressLocality") or "").strip()
            spots_.append((town.title() if town.isupper() and len(town) > 3 else town, str(land.get("name") or "") if isinstance(land, dict) else str(land or "")))
    here = [x for x in spots_ if not x[1] or core.place("", x[1])]                                        # Hyderabad in Pakistan
    if spots_ and not here:
        return None, ""
    where = spots(here) or j.where
    spot = core.place(where[:3000])
    if not spot:
        return None, ""
    where = " ; ".join(sorted(where.split(" ; "), key=lambda x: core.place(x) != spot))                   # the page shows the first one
    title = re.sub(r"\s+", " ", core.html.unescape(str(ad.get("title") or ""))).strip()
    return j._replace(title=title or j.title, where=where, date=day(ad.get("datePosted"))), str(ad["description"])


def posting(x):
    """The job inside the data of an Apple page."""
    if isinstance(x, dict) and isinstance(x.get("minimumQualifications"), str):
        return x
    return next((hit for y in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else ()) if (hit := posting(y))), None)


def listing(system, b, known, stop):
    """All lists of one board. Half of the time is for the pages, the rest for the texts: so every search gets further."""
    stop, got = stop if system in ("am", "an", "fh") else time.time() + (stop - time.time()) / 2, []       # these bring the texts with the list
    for get in PAGES[system](b):
        try:
            got.append(turn(get, known, stop))
        except Cut:
            if not any(jobs for jobs, _ in got):
                raise
            got.append(([], False))
    jobs = {}
    for j in (j for found, _ in got for j in found):
        jobs.setdefault(j.id, j)
    return list(jobs.values()), system != "an" and all(whole for _, whole in got)                          # an: its list ends after seven days, so a missing job can still be open


def line(system, token):
    """Boards that wait for each other: Workday counts requests per cluster."""
    return "wd " + WORKDAY[token].split(".")[1].split("/")[0] if system == "wd" else system


# ---- the text of one job ----
def oracle_job(host, site, i):
    return f'https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder=ById;Id="{i}",siteNumber={site}'


def full_text(j):
    if j.system == "wd":
        host, _, path = j.url.partition(".myworkdayjobs.com/")
        site, _, path = path.partition("/")
        return sources.call("wd", f"{host}.myworkdayjobs.com/wday/cxs/{host[8:].split('.')[0]}/{site}/{path}")[0]["jobPostingInfo"]["jobDescription"]
    if j.system == "or":
        host, site = ORACLE[j.board]
        x = sources.call("or", oracle_job(host, site, j.id))[0]["items"][0]
        return "\n".join(f"<h3>{name}</h3>\n{x.get(f'External{field}Str') or ''}" for name, field in (("", "Description"), ("Responsibilities", "Responsibilities"), ("Qualifications", "Qualifications")))
    if j.system == "ef":
        host, domain = EIGHTFOLD[j.board.rpartition("-")[0]]
        return sources.call("ef", f"https://{host}/api/pcsx/position_details?position_id={j.id}&domain={domain}&hl=en")[0]["data"]["jobDescription"]
    if on_page(j):
        return advert(j)[1]
    page = sources.call(j.system, j.url, raw=True)[0].decode("utf-8", "replace")
    if j.system == "sm":
        page = re.sub(r"(?s)<(script|style|svg)\b.*?</\1>", " ", page)
        return (re.search(r"(?s)<main\b.*?</main>", page) or [page])[0]
    x = posting(json.loads(json.loads(re.search(r'JSON\.parse\(("(?:\\.|[^"\\])*")\)', page)[1])))
    return "\n".join(f"<h3>{name}</h3>\n{x.get(field) or ''}" for name, field in (("", "jobSummary"), ("", "description"), ("Minimum qualifications", "minimumQualifications"), ("Preferred qualifications", "preferredQualifications")))


# ---- lists with jobs of many companies: sources.INDEXES ----
RECRUITERS = re.compile(r"(?i)^\W*(?:jobgether|clera|onhires|weekday|toogeza|progress partners|distro|smart working solutions|remote people|hire ?hangar|clanx|pavago|avomind|gramian|turing|idelsoft|arting digital|talentuch|techsa|teamative|resourceful talent|sourcefit|helpware|omniit|20four7va|bilge adam|cynet (?:corp|systems))\b")
short = lambda name: hashlib.sha1(name.encode()).hexdigest()[:12]                                          # their names are long, and thousands are remembered

READER = {"fh": 2, "": 3}                                         # a higher number: read all pages of freehire.me, or of all other systems, again
TEST_PORTAL = re.compile(r"(?i)-(?:dev|test|uat|stage)\d*(?=[-.])|^internaljobs\.")                         # freehire.me also reads the test portals of some companies: their jobs are closed long ago
ASKED = ("greenhouse", "ashby", "lever", "oracle")                                                         # sources.still_open() can ask these
COMPANIES = pathlib.Path(__file__).parent.parent / "data/index.txt"
INDEX = "https://freehire.me/api/v1/agent/jobs/search"
ASK = {"source_type": "ats,company", "posting_language": "en", "open_within_days": 30, "via_recruiter": "false", "employment_type_exclude": "internship,contract,freelance,part_time",
       "sort": "created_at", "order": "desc", "description_format": "text", "limit": 100}
AREA = {"de": {"countries": "DE", "company_type_exclude": "outstaff,agency"}, "in": {"countries": "IN"},
        "eu": {"regions": "eu,global", "work_mode": "remote", "company_type_exclude": "outsource,outstaff,agency"},
        "ww": {"countries": ",".join(core.WORLD), "company_type_exclude": "outsource,outstaff,agency"},
        "ab": {"countries": "GB,IE,CH,NL,PL,EE,LV,LT,AT,SE,DK,NO,FI,ES,PT,FR,IT,BE,LU,CZ,HU,RO,BG,GR,AE", "company_type_exclude": "outsource,outstaff,agency"}}
WORK = {"software": "software_engineering", "web": "backend,frontend,fullstack,mobile", "cloud": "devops,sre,security,architecture,qa,embedded", "data": "data_engineering,data_science,data_analytics,ml_ai,ai_engineering"}


def ours(land="ab"):
    """slug at freehire.me -> our name for the company. "+": its own board is read here for Germany and India, so it is asked for only abroad"""
    if land == "ww":
        from . import page, run                                   # outside Europe only companies that sponsored visas before: thousands of others have no sign of it
        known = set().union(*(names for code, names in page.sponsors().items() if code in core.WORLD))
        return {s: name for s, name in ours().items() if run.plain(name) in known}
    rows = (x.split("=") for x in open(COMPANIES, encoding="utf-8").read().partition("\n")[2].split())
    return {s.lstrip("+"): name.replace("_", " ") for s, name in rows if land == "ab" or s[0] != "+"}


def index(b):
    """freehire.me: open jobs of many company portals. One board = one place and one kind of work, "de-data"."""
    land, _, work = b.partition("-")
    names = ours()
    query = urlencode({**ASK, **AREA[land], "category": WORK[work], **({"company_slug": ",".join(ours(land))} if land in ("in", "ab", "ww") else {})}, safe=",")

    def get(start):
        data, jobs = sources.call("fh", f"{INDEX}?{query}&offset={start}")[0], []
        if data["meta"].get("ignored_params") or data["meta"].get("ignored_values"):
            raise LookupError("a filter is not known any more")                                            # the answer would be all jobs of the world
        for j in data["data"]:
            if TEST_PORTAL.search(re.split("[/:]", str(j.get("external_id") or ""))[0]):
                continue
            lands = {str(c).lower() for c in j.get("countries") or []}
            if RECRUITERS.search(j["company"]) or land in ("eu", "ab", "ww") and lands & {"de", "in"} or not str(j.get("apply_url")).startswith("https://"):
                continue                                                                                   # "eu": the other boards bring the jobs in Germany and India
            where = j.get("location") or ", ".join(j.get("cities") or [])
            sure = lands == {land} or land in lands and (core.vague(where) or re.search(rf"\b{land.upper()}\b", where))     # "Wroclaw" with Poland and Germany is not Germany
            code = next((c for c in sorted(lands) if c in core.COUNTRY and (c.upper() in core.WORLD) == (land == "ww")), "") if land in ("ab", "ww") else land if sure or land == "eu" and not lands else ""
            if land == "ww" and code and not core.world(where) and not core.vague(where):
                where = f"{where} ; {core.COUNTRY[code]}"
            if land == "ab" and code and not core.abroad(where):                                           # "Derby" alone says little on the page
                where = f"{where} ; {core.COUNTRY[code]}" if lands <= {c for c in core.COUNTRY if c.upper() not in core.WORLD} else core.COUNTRY[code]
            jobs.append(sources.Job("fh", b, short(j["public_slug"]), names.get(j.get("company_slug"), j["company"]), j["title"], where, code,
                                    day(j.get("posted_at") or j.get("created_at")), j["apply_url"], j.get("description") or "", str((j.get("enrichment") or {}).get("employment_type") or "").replace("_", " "),
                                    f"{j['source']}|{j.get('external_id')}" if j.get("source") in ASKED else "", day(j.get("last_seen_at"))))
        return jobs, len(data["data"]), data["meta"]["total"]
    return [get]


def arbeitnow(b):
    """The free API of arbeitnow.com: the jobs of the last seven days, the newest first."""
    number = itertools.count(1)

    def get(start):
        try:
            data = sources.call("an", f"https://www.arbeitnow.com/api/job-board-api?page={next(number)}")[0]
        except sources.Paused:                                   # 50 calls are allowed, and other programs on the computers of GitHub share the address
            if start:
                return [], 0, 0                                  # the newest part is better than nothing
            raise
        rows = data["data"]
        jobs = [sources.Job("an", b, short(j["slug"]), j["company_name"], j["title"], j["location"] + (" ; Remote" if j.get("remote") else ""), "", time.strftime("%Y-%m-%d", time.gmtime(j["created_at"])),
                            j["url"], j["description"], " ".join(j.get("job_types") or [])) for j in rows if not RECRUITERS.search(j["company_name"])]
        return jobs, len(rows), start + len(rows) + bool(data["links"].get("next"))
    return [get]


FILES = {"pe": personio, "xf": feed, "rc": recruitee, "wk": workable, "le": lever}
PAGES = {"wd": workday, "or": oracle, "ef": eightfold, "am": amazon, "ap": apple, "an": arbeitnow, "fh": index, "sm": sitemap}
XML = {"pe", "xf"}


# ---- for the mode doctor ----
NO_FILE = {"api.ashbyhq.com"}                                    # answers 401 to every address that it does not know, also to robots.txt (December 23, 2026): there is no such file
_rules = {}


def allowed(url):
    """What robots.txt says about this address for every client."""
    u = urlsplit(url)
    base = f"{u.scheme}://{u.netloc}"
    if base not in _rules:
        rules, on, last = [], False, ""
        try:
            text = sources.call("", base + "/robots.txt", raw=True)[0].decode("utf-8", "replace")
        except sources.urllib.error.HTTPError as e:
            text = "User-agent: *\nDisallow: /" if e.code in (401, 403) and u.netloc not in NO_FILE else ""
        for x in text.splitlines():
            k, _, v = x.split("#")[0].partition(":")
            k, v = k.strip().lower(), v.strip()
            if k == "user-agent":
                on = (on if last == "user-agent" else False) or v == "*"
            elif k in ("allow", "disallow") and on and v:
                rules.append((len(v), k == "allow", re.compile(re.escape(v).replace(r"\*", ".*").replace(r"\$", "$"))))
            last = k
        _rules[base] = rules
    path = u.path + ("?" + u.query if u.query else "")
    return max(((n, a) for n, a, r in _rules[base] if r.match(path)), default=(0, True))[1]


def look(b, j):
    """One job of a new list, closely: is there a text, does its link open and show the title? Only public facts."""
    out = [f"{b.system}/{b.token}", f"place {core.place(j.where, j.country, b.home)} from {j.where[:40]!r}", f"date {j.date}"]
    try:
        out.append(f"text {len(sources.full_text(j))}")
    except Exception as e:
        out.append(f"text {type(e).__name__} {getattr(e, 'code', '')}")
    try:
        flat = lambda s: re.sub(r"\W+", " ", core.html.unescape(s)).lower()
        page = sources.call("", j.url, raw=True)[0].decode("utf-8", "replace") if allowed(j.url) else None
        out.append("link closed to programs" if page is None else f"link opens, title {'seen' if flat(j.title).strip() in flat(page) else 'not in the page source'}")
    except Exception as e:
        out.append(f"link {type(e).__name__} {getattr(e, 'code', '')}")
    return " | ".join(out)
