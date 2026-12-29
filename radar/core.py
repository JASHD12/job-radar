"""Kit -> profile, and the rules that compare a job with it. Reads only, writes nothing."""
import collections, html, io, json, math, os, pathlib, re, time, unicodedata, zipfile, zlib
import yaml

# ---- 1. Kit: plain data in, profile out. Nothing from the kit is ever executed. ----
NEEDED, OPTIONAL = ("skills_bank.yaml", "experience_bank.yaml"), ("vocab.yaml", "claims_policy.yaml")
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
TOKEN = re.compile(r"[^\W_]+(?:\+\+|\+|#)?")
MONTH = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
LEVELS = ["none", "a1", "a2", "b1", "b2", "c1", "c2", "native"]
PERMIT_WORD = re.compile(r"(?i)visa|permit|aufenthg")


class Held(Exception):
    """This kit is not used. The last accepted profile stays."""


def words(s):
    return tuple(w.lower() for w in TOKEN.findall(str(s)))


def strings(v):
    if isinstance(v, str):
        return [v]
    return [str(x) for x in v if isinstance(x, (str, int, float))] if isinstance(v, (list, dict)) else []


def rows(v):
    return [x for x in (v.values() if isinstance(v, dict) else v if isinstance(v, list) else []) if isinstance(x, dict)]


def decode(raw):
    for enc in ("utf-8-sig", "utf-16"):
        try:
            return raw.decode(enc)
        except UnicodeError:
            pass
    raise Held("has an unknown text encoding")


def table(raw):
    if raw is None:
        raise Held("is missing")
    try:
        v = yaml.load(decode(raw), LOADER)
    except (yaml.YAMLError, ValueError, RecursionError):         # ValueError: a date like 2026-02-30
        raise Held("cannot be read")
    if not isinstance(v, dict) or not v:
        raise Held("is not a table")
    return v


def read_kit(path):
    """Zip or folder. Files are found by name anywhere except in backups/ and out/. Of two copies the one nearer to the top wins."""
    kit = {"ads": {}, "content": {}}
    if not hasattr(path, "read") and os.path.isdir(path):        # pack a folder in memory: the same rules for both
        top, path = pathlib.Path(path), io.BytesIO()
        with zipfile.ZipFile(path, "w", strict_timestamps=False) as z:
            for f in top.rglob("*"):
                if f.is_file() and (f.name in NEEDED + OPTIONAL or f.name.startswith("jobs_") or f.parent.name == "content"):
                    z.write(f, f.relative_to(top))
    try:
        with zipfile.ZipFile(path) as z:
            for i in sorted(z.infolist(), key=lambda i: (-i.filename.count("/"), i.date_time)):
                *folders, name = i.filename.split("/")
                if not name or {"backups", "out"} & set(folders) or i.file_size > 5_000_000:
                    continue
                if name in NEEDED + OPTIONAL:
                    kit[name] = z.read(i)
                elif re.fullmatch(r"jobs_.+\.txt", name):
                    kit["ads"][name] = z.read(i).decode("utf-8", "replace")
                elif folders[-1:] == ["content"] and name.endswith(".yaml"):
                    kit["content"][name] = z.read(i)
    except (zipfile.BadZipFile, zlib.error, RuntimeError, OSError, EOFError, ValueError) as e:
        raise Held(f"the zip cannot be read ({type(e).__name__})")
    return kit


def months(text):
    """'Jan 2025 - Sep 2026' or '2025-01 - 2026-09' -> every month as a number, both ends included. No end = until today."""
    text = re.sub(r"\b(\d{4})-(0[1-9]|1[0-2])\b(?:-\d\d)?", lambda m: f"{list(MONTH)[int(m[2]) - 1]} {m[1]}", str(text or ""))
    name = rf"(?:{'|'.join(MONTH)})[a-z]*\.?"
    text = re.sub(rf"(?i)\b({name})\s*(?=(?:-|–|to)\s*{name}\s+(\d{{4}}))", r"\1 \2 ", text)       # "Mar - Aug 2024"
    m = [int(y) * 12 + MONTH[a.lower()] for a, y in re.findall(r"(?i)\b(" + "|".join(MONTH) + r")[a-z]*\.?\s+(\d{4})", text)]
    today = time.gmtime().tm_year * 12 + time.gmtime().tm_mon - 1
    return set(range(m[0], min(m[1] if len(m) > 1 else today, today) + 1)) if m else set()


def small(name):
    """Only letters and digits: the skill says "Acorn GmbH", the job "acorn-gmbh"."""
    return re.sub(r"[\W_]+", "", str(name or "").lower())


def metas(kit):
    """The head (`meta`) of every CV in content/. One damaged file never matters."""
    for raw in kit["content"].values():
        try:
            m = table(raw).get("meta")
        except Held:
            continue
        if isinstance(m, dict):
            yield m


def applications(kit):
    """(company, role, name of its saved ad) of every application"""
    return sorted({(str(m["company"]), str(m.get("role") or ""), str(m.get("ad") or "")) for m in metas(kit) if m.get("company") and not m.get("generic") and not m.get("template")})


def own_ads(kit):
    """The saved ads of the applications. The others are a sample of the market. A kit whose applications name no ads: all count."""
    apps = applications(kit)
    mine = {ad for _, _, ad in apps} & set(kit["ads"])
    return {n: kit["ads"][n] for n in sorted(mine)} if len(mine) >= max(30, len(apps) / 2) else kit["ads"]


def role_cvs(kit):
    """Ready CVs of the kit: {"india": {"swe": "Software Engineer"}}"""
    out = collections.defaultdict(dict)
    for m in metas(kit):
        if m.get("generic") and all(m.get(k) for k in ("role_cv", "role", "market")):
            out[str(m["market"]).replace("_", "-")][str(m["role_cv"])] = str(m["role"])
    return dict(out)


def slim(kit):
    """What may leave the computer: the same kit without name, address, phone, e-mail, CV texts and letters."""
    skills, xp = table(kit.get(NEEDED[0])), table(kit.get(NEEDED[1]))
    skills = skills["skills"] if isinstance(skills.get("skills"), dict) else skills
    base = xp.get("base") if isinstance(xp.get("base"), dict) else {}
    keep = lambda x, names: {k: x[k] for k in names if k in x}
    dump = lambda v: yaml.safe_dump(v, allow_unicode=True, sort_keys=False).encode()
    out = {n: kit[n] for n in OPTIONAL if n in kit}
    out[NEEDED[0]] = dump({str(s): keep(v, ("aliases", "ad_only", "companies")) if isinstance(v, dict) else {} for s, v in skills.items()})
    person = {"base": {"languages": base.get("languages"), "contact": PERMIT_WORD.findall(str(base.get("contact"))),
                       "education": [keep(e, ("date", "title")) for e in rows(base.get("education"))]}} if base else {}
    out[NEEDED[1]] = dump({**{g: [keep(x, ("id", "date", "title", "tools", "internship")) for x in rows(xp.get(g))] for g in ("jobs", "projects")}, **person})
    heads = [dict(zip(("company", "role", "ad"), x)) for x in applications(kit)] + [{"generic": True, "market": m, "role_cv": k, "role": r} for m, x in role_cvs(kit).items() for k, r in x.items()]
    cvs = {f"cv_{zlib.crc32(json.dumps(h).encode()):08x}.yaml": dump({"meta": h}) for h in heads}          # not the kit's own file names: they can hold a name
    return {**out, "ads": {n: re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "", ad) for n, ad in own_ads(kit).items()}, "content": cvs}


def files(kit):
    """The same kit as files, name -> bytes. Written into a folder and read back with read_kit() it gives the same profile."""
    return {**{n: kit[n] for n in NEEDED + OPTIONAL if n in kit}, **{n: ad.encode() for n, ad in kit["ads"].items()},
            **{"content/" + n: raw for n, raw in kit["content"].items()}}


def save(p):
    """Profile -> text of profile.json, without loss (JSON knows no tuples and no sets)."""
    flat = {k: {" ".join(t): v for t, v in p[k].items()} for k in ("own", "tools", "gap", "names")}
    sets = {"never": sorted(" ".join(t) for t in p["never"]), "tech": sorted(p["tech"]), "jobs": sorted(p["jobs"])}
    part = {n: yaml.safe_dump(v, allow_unicode=True, sort_keys=False) for n, v in p["part"].items()}
    return json.dumps({**p, **flat, **sets, "part": part}, ensure_ascii=False, indent=0, sort_keys=True)


def load(text, part=False):
    """Text of profile.json -> profile. part=True only for the next kit check: profile(kit, last) needs it, the search does not."""
    q = json.loads(text)
    q = {"names": {}, "cvs": {}, "sent": [[c, [], None] for c, _ in q["applied"]], **q}          # a profile made before these fields existed
    flat = {k: {tuple(t.split()): v for t, v in q[k].items()} for k in ("own", "tools", "gap", "names")}
    return {**q, **flat, "never": {tuple(t.split()) for t in q["never"]}, "tech": set(q["tech"]), "jobs": set(q["jobs"]),
            "applied": [tuple(x) for x in q["applied"]], "df": collections.Counter(q["df"]),
            "part": {n: yaml.load(v, LOADER) for n, v in q["part"].items()} if part else None}


def profile(kit, last=None):
    part = {}
    for name in NEEDED + OPTIONAL:
        try:
            part[name] = table(kit.get(name))
        except Held as why:
            if name in NEEDED or not last:
                raise Held(f"{name} {why}")
            part[name] = last["part"][name]                      # damaged optional file: keep the last good one
    skills, xp, vocab, claims = (part[n] for n in NEEDED + OPTIONAL)
    skills = skills["skills"] if isinstance(skills.get("skills"), dict) else skills
    jobs, projects = rows(xp.get("jobs")), rows(xp.get("projects"))
    job_tools, project_tools = ({words(t) for x in g for t in strings(x.get("tools"))} for g in (jobs, projects))
    never = {words(t): str(t) for t in strings(claims.get("never_claim"))}
    own, proof, aliases, proven = {}, {}, [], {}
    for skill, v in skills.items():
        v = v if isinstance(v, dict) else {}
        skip = set(never) | {words(a) for a in strings(v.get("ad_only"))} | {()}
        phrases = {words(a) for a in [skill] + strings(v.get("aliases"))} - skip
        if phrases:
            name = str(skill) if words(skill) in phrases else " ".join(min(phrases))               # a never-claim name is never shown
            proof[name] = 1.0 if v.get("companies") or phrases & job_tools else 0.7 if phrases & project_tools else 0.45
            proven[name] = phrases, {small(c) for c in strings(v.get("companies"))}
            own.setdefault(words(name), name)
            aliases += [(t, name) for t in sorted(phrases)]
    for t, name in aliases:                                      # second, so that "rag" means the skill rag and not an alias of llm
        own.setdefault(t, name)
    same, listed = vocab.get("synonyms"), vocab.get("tech")
    for term, others in same.items() if isinstance(same, dict) else ():        # "k8s" counts as kubernetes
        for o in strings(others) if words(term) in own else []:
            if words(o) and words(o) not in never:
                own.setdefault(words(o), own[words(term)])
    tech = [i if isinstance(i, str) else str(i.get("term") or "") for i in (listed if isinstance(listed, (list, dict)) else []) if isinstance(i, (str, dict))]
    tools = {words(t): t for t in tech if words(t) and words(t) not in own and not CORE.search(t)}       # "SDE-2" is a job title, no tool
    base = xp.get("base") if isinstance(xp.get("base"), dict) else {}
    german = re.search(r"(?i)(?:german|deutsch)\W{0,6}(a1|a2|b1|b2|c1|c2|native)", str(base.get("languages")))
    done = lambda e: max(months(e.get("date")) or {10 ** 6}) < time.gmtime().tm_year * 12 + time.gmtime().tm_mon - 1
    person = {"german": german.group(1).lower() if german else "none",
              "permit": bool(PERMIT_WORD.search(str(base.get("contact")))),
              "master": any(re.search(r"(?i)\bm\.?\s?sc|master", str(e.get("title"))) and done(e) for e in rows(base.get("education")))}
    if last and not base:
        person = {k: last[k] for k in person}
    worked = {j: months(x.get("date")) for x in jobs for j in [str(x.get("id") or x.get("title"))]}
    intern = set().union(*(months(x.get("internship")) for x in jobs)) if jobs else set()
    since = {}                                                   # skill -> years in the jobs that prove it
    for name, (phrases, firms) in proven.items():
        at = [worked[str(x.get("id") or x.get("title"))] for x in jobs if small(x.get("id")) in firms - {""} or phrases & {words(t) for t in strings(x.get("tools"))}]
        if n := len(set().union(*at) - intern):
            since[name] = round(n / 12, 2)
    ads, apps = own_ads(kit), applications(kit)
    p = {"part": part, "own": own, "proof": proof, "since": since, "tech": {own[words(t)] for t in tech if words(t) in own}, "tools": tools, "gap": {**{t: n for t, n in never.items() if t not in own}, **tools},
         "never": set(never), "jobs": {j for j, m in worked.items() if m},
         "years": len(set().union(*worked.values(), set()) - intern) / 12, **person,
         "applied": sorted({x[:2] for x in apps}) or (last["applied"] if last else []), "cvs": role_cvs(kit),
         "names": {**{words(t): t for t in tech if words(t) in own}, **{words(s): s for s in proof if own.get(words(s)) == s}}}       # what an ad can name itself: for the cards
    if len(ads) >= 30 or not last:
        names, head = sorted(ads), lambda n: ads.get(n, "").strip().split("\n", 1)[0].split("|")[0]
        p["n"], p["ads"] = len(ads), [sorted(pieces(ads[n])) for n in names]
        p["df"] = collections.Counter(t for ad in ads.values() for t in set().union(*found(p, ad)))
        p["sent"] = [[c, sorted({same_job("", "", x)[2] for x in (r, head(ad)) if 0 < len(x.split()) <= 16}), names.index(ad) if ad in ads else None] for c, r, ad in apps]
    else:
        p["n"], p["df"], p["ads"], p["sent"] = last["n"], last["df"], last.get("ads", []), last.get("sent", [])
    return p


SPELLED = {"c": "C", "go": "Go GO", "net": "NET", "make": "", "rest": "REST", "spring": "Spring", "express": "Express", "spark": "Spark", "excel": "Excel",
           "swift": "Swift"}                                     # also plain English: a skill only when written like this


def pieces(text):
    """A sample of the four-word pieces of a text. Two copies of one ad share most of them, two ads of one company less than half."""
    w = re.findall(r"\w+", str(text).lower())
    return {h for i in range(len(w) - 3) if not (h := zlib.crc32(" ".join(w[i:i + 4]).encode())) % 4}


def found(p, text):
    """The skills owned and the tools missing in a text. Longest phrase first, up to six words."""
    raw = TOKEN.findall(str(text))
    w, own, gap, i = tuple(x.lower() for x in raw), set(), set(), 0
    while i < len(w):
        for n in range(min(6, len(w) - i), 0, -1):
            t = w[i:i + n]
            if n == 1 and t[0] in SPELLED and (raw[i] not in SPELLED[t[0]].split() or w[i + 1:i + 2] in (("level",), ("suite",), ("beyond",), ("above",), ("to",))):
                break
            one = t[:-1] + (t[-1][:-1],) if t[-1].endswith("s") and not (n == 1 and t[0][:-1] in SPELLED) else t      # "makes" is not Make
            hit = p["own"].get(t) or p["own"].get(one)
            if hit:
                own.add(hit)
                break
            hit = p["gap"].get(t) or p["gap"].get(one)
            if hit:
                gap.add(hit)
                break
        i += n
    return own, gap


def gate(new, old, ads):
    """Raise Held unless the new profile is a believable next version of the old one. Vague new skills ("team") are no
    reason to hold a kit: words that stand in most ads get almost no weight in score()."""
    if len(new["proof"]) < 30:
        raise Held(f"only {len(new['proof'])} skills found")
    if not new["jobs"]:
        raise Held("no dated job found")
    if not old:
        return
    alive = {s for t, s in old["own"].items() if t in new["own"]}
    gone = set(old["proof"]) - alive
    if len(gone) > 0.03 * len(old["proof"]):
        raise Held(f"{len(gone)} of {len(old['proof'])} known skills are gone")
    if len(new["jobs"]) < len(old["jobs"]):
        raise Held(f"dated jobs fell from {len(old['jobs'])} to {len(new['jobs'])}")
    if len(new["jobs"] & old["jobs"]) < len(old["jobs"]) / 2:
        raise Held("other employers: another person's kit?")
    lost = [k for k in ("german", "permit", "master") if old[k] not in ("none", False) and new[k] in ("none", False)]
    if lost:
        raise Held(f"experience_bank.yaml: can no longer read {', '.join(lost)}")
    now, before = (len(p["tech"]) + len(p["tools"]) for p in (new, old))
    if now < 0.9 * before:
        raise Held(f"vocab.yaml: technology words fell from {before} to {now}")
    if len(new["never"]) < 0.75 * len(old["never"]):
        raise Held(f"never-claim list fell from {len(old['never'])} to {len(new['never'])}")
    fits = lambda p: {k for k, ad in ads.items() if judge(p, ad.split("\n", 1)[0], ad, "DE")[0] in ("good fit", "gap")}
    before, now = fits(old), fits(new)
    if len(before - now) > 0.05 * max(1, len(before)):
        raise Held(f"{len(before - now)} of {len(before)} saved ads no longer fit")


# ---- 2. Rules ----
COUNTRY = {c: name for name, codes in (x.split("=") for x in ("Germany=de deu;India=in ind;United Kingdom=gb gbr uk;Ireland=ie irl;Switzerland=ch che;Netherlands=nl nld;Poland=pl pol;Estonia=ee est;Latvia=lv lva;"
           "Lithuania=lt ltu;Austria=at aut;Sweden=se swe;Denmark=dk dnk;Norway=no nor;Finland=fi fin;Iceland=is isl;Spain=es esp;Portugal=pt prt;France=fr fra;Italy=it ita;Belgium=be bel;Luxembourg=lu lux;"
           "Czechia=cz cze;Slovakia=sk svk;Hungary=hu hun;Romania=ro rou;Bulgaria=bg bgr;Croatia=hr hrv;Slovenia=si svn;Greece=gr grc;Cyprus=cy cyp;Malta=mt mlt;United Arab Emirates=ae are;"
           "United States=us usa;Canada=ca can;Australia=au aus;New Zealand=nz nzl;Singapore=sg sgp;Japan=jp jpn;South Korea=kr kor;Hong Kong=hk hkg;Taiwan=tw twn;Malaysia=my mys").split(";")) for c in codes.split()}      # only for real country fields
# written without umlauts: place() reads "München", "Muenchen" and "Munchen" as "munchen". `land` = the country or a region, everything else is a city
GERMANY = re.compile(r"(?i)\b(?:(?P<land>germany|deutschland\w*|bundesweit|dach|bavaria|bayern|hessen?|saxony|sachsen|thuringia|thuringen|brandenburg|saarland|"
                     r"nrw|nordrhein|north rhine|rheinland|rhineland|wurttemberg|schleswig|niedersachsen|mecklenburg|(?-i:DEU|GER))|berlin|munich|munchen|hamburg|"
                     r"cologne|koln|frankfurt|stuttgart|karlsruhe|dusseldorf|leipzig|dresden|heidelberg|bonn|nuremberg|nurnberg|aachen|darmstadt|"
                     r"walldorf|potsdam|mannheim|freiburg|hannover|bremen|bremerhaven|dortmund|essen|erlangen|regensburg|augsburg|garching|ulm|"
                     r"wolfsburg|ingolstadt|jena|heilbronn|neckarsulm|bochum|kaiserslautern|saarbrucken|braunschweig|bielefeld|münster|muenster|"
                     r"mainz|wiesbaden|kiel|rostock|magdeburg|gottingen|kassel|paderborn|koblenz|leverkusen|wuppertal|duisburg|solingen|oldenburg|"
                     r"osnabruck|chemnitz|erfurt|siegen|ditzingen|boblingen|sindelfingen|leonberg|friedrichshafen|oberkochen|goppingen|ottobrunn|"
                     r"taufkirchen|aschheim|unterfohring|montabaur|zweibrucken|blaustein|halle|ludwigshafen|wurzburg|furth|lubeck|monchengladbach|"
                     r"mulheim|gutersloh|tubingen|reutlingen|pforzheim|konstanz|ravensburg|offenbach|hanau|eschborn|bad homburg|neuss|krefeld|"
                     r"gelsenkirchen|oberhausen|hagen|hamm|trier|cottbus|hildesheim|gie(?:ss|ß)en|marburg|fulda|bamberg|bayreuth|landshut|passau|"
                     r"rosenheim|ismaning|unterhaching|unterschlei(?:ss|ß)heim|hallbergmoos|oberpfaffenhofen|gilching|martinsried|planegg|"
                     r"herzogenaurach|renningen|gerlingen|esslingen|ettlingen|weinheim)\b")
INDIA = re.compile(r"(?i)\b(india|bengaluru|bangalore|hyderabad|pune|gurgaon|gurugram|noida|mumbai|chennai|delhi|kolkata|ahmedabad|kochi|goa|"
                   r"coimbatore|mohali|chandigarh|jaipur|indore|trivandrum|thiruvananthapuram|vadodara|lucknow|gift city|gandhinagar|nagpur|"
                   r"nashik|thane|mysore|mysuru|mangaluru|visakhapatnam|vijaya?wada|bhubaneswar|bhopal|madurai|karnataka|maharashtra|"
                   r"telangana|tamil nadu|haryana|uttar pradesh|andhra pradesh|kerala|gujarat|rajasthan|west bengal|(?-i:IND))\b")
NO_PLACE = re.compile(r"(?i)(?:\W*\b(?:fully|100|remote|first|home\s?office|head\s?quarters?|hq|n/?a|hybrid|office|on-?site|in-?office|distributed|flexible|multiple|"
                      r"various|locations?|or|talent pool)\b)*\W*")
REMOTE_EU = re.compile(r"(?i)(remote|home[\s-]based|anywhere)[^;]*\b(europe|european union|emea|eu|cet|worldwide|global(?:ly)?)\b|"
                       r"\b(europe|emea|eu)\b[^;]*(remote|home)")
WIDE = re.compile(r"(?i)\W*(?:(?:western|central|us|usa|uk|or|and)\W+)*(?:europe|european union|eu|emea|worldwide|global|anywhere)\b(?:\W+(?:or|and|us|usa|uk|only))*\W*")
CODE = (r"software|swe|sw|sde|sdet|front[\s-]?end|back[\s-]?end|full[\s-]?stack|web|api|java|python|golang|go(?![\s-]to\b)|cloud|platform|"
        r"infrastructure|dev\s?ops|devsecops|site\sreliability|sre|ml|mlops|llm|llmops|genai|ai|ki|a\.i\.|machine\slearning|deep\slearning|"
        r"nlp|data(?!\s?cent(?:er|re))|database|etl|agentic|agents?|microservices?|security|identity|observability|computer\svision")
KIND = CODE + (r"|product|founding|analytics|applied|research|inference|integrations?|automation|deployed|deployment|solutions?|systems?|"
               r"algorithmic|applications?|growth|qa|quality\sassurance|test(?:ing)?|middleware|bi|business\sintelligence|performance|"
               r"reliab\w+|implementation|productivity|developer\sexperience|devx|quant(?:itative)?|foundation\smodels?|prompt|context|low[\s-]latency")
# a KIND word before the role ("Product Engineer") or a CODE word after it ("Engineer, Cloud")
CORE = re.compile(rf"(?ix)\b({KIND})\b[^|]*?\b(engineer(?:s|ing)?|developers?|entwickler(?:in)?|programmer|scientist|architect)\b"
                  rf"|\b(engineers?|engineering|developers?|entwickler\w*|architect)\b[^|]{{0,30}}\b({CODE})\b|\b(ai|ml|llm|nlp|machine\slearning)\b[^|]*\bresearcher\b"
                  r"|\bmembers?\sof\s(?:the\s)?technical\sstaff\b|\bmts\b|\b(?:sde\d?|sdet|swe|sre|dev\s?ops|mlops)\b|\bsoftwareentwickl\w*|\b(?:data|applied|decision)\sscien(?:ce|tist)\b"
                  r"|\b(?:ai|ml|genai)\s(?:deployment\s)?(?:specialist|strategist|consultant)\b|\brobot\slearning\b"
                  r"|\b(?:software|web|anwendungs|app|back[\s-]?end|front[\s-]?end|full[\s-]?stack|daten(?:bank)?|data|cloud|dev\s?ops|ki|ai|ml|"
                  r"machine\slearning|java|python)[\s-]?(?:entwickler|ingenieur|architekt)\w*"
                  r"|^engineering\s*,|^(?:(?:senior|sr\.?)\s)?(?:tech(?:nical)?\slead|lead\sdeveloper)\b|\bdeployment\sstrategist\b"
                  r"|^(?:(?:senior|sr\.?|junior|mid(?:-level)?|lead|java|python|node(?:\.?js)?|golang|go|react)[\s/]+)*(?:back[\s-]?end|front[\s-]?end|full[\s-]?stack)$"
                  r"|^(?:(?:senior|sr\.?|junior|associate|expert|graduate|mid(?:-level)?)[\s/]+)*(?:engineer|developer)(?:\s(?:i{1,3}|iv|\d))?$")
OUT = re.compile(r"(?ix)\b(pre-?sales|marketing\s(?:manager|engineer)|product\smarketing|product\sowner|scrum|"
                 r"application\sscientist|finance\smanager|mechanical|electrical|civil|firmware|fpga|asic|"
                 r"emb|embedded(?!\s(?:data|finance|payments?|analytics|insurance|banking|lending))|rtl|analog|vlsi|physical\sdesign|mes|process\sengineer|field\sservice|network\sengineer|"
                 r"support\sengineer|technician|nurse|teacher|director|vp|vice\spresident|head\sof|chief|manager|principal|distinguished|"
                 r"fellow|game\s?play|(?<!software\s)quality\sengineer|content\sdeveloper|business\sdeveloper|project\sdeveloper|kernel|plc|scada|"
                 r"field\sapplication)(?=\W|$)")
AREA = re.compile(r"(?i)\b(sales|account|recruit\w+|talent|hr|manufacturing|solar|hardware|silicon)\b")      # out only before the role: "Sales Engineer", but not "Software Engineer, Sales Platform"
ROLE = re.compile(r"(?i)\b(engineers?|developers?|entwickler(?:in)?|programmer|development\sexpert|tech(?:nical)?\slead)\b")
NAMED = re.compile(r"(?i)(?<![\w.])(java|python|javascript|typescript|golang|go(?![\s-]to\b)|rust|c\+\+|c#|\.net|node(?:\.js)?|react|angular|vue|sql|"
                   r"kotlin|scala|php|ruby|ror|swift|perl|sap|abap|oracle|salesforce|servicenow|sharepoint|wordpress|pega|mainframe|cobol|"
                   r"d365|dynamics|ios|android|mobile|unity(?!\s+catalog))(?![\w+#])")          # languages and platforms a title can name
NEAR = {"kotlin", "scala"}                                       # close to Java: a small gap, no reason to drop the job
STUDENT = re.compile(r"(?i)\b(intern(ship)?|working student|\w*student\w*|trainee|praktik\w+|apprentic\w*|ausbildung\w*|dual(es)? stud\w*|"
                     r"thesis|\w*abschlussarbeit)\b")
CONTRACT = re.compile(r"(?i)\b(freelanc\w*|contractor|contract|part[- ]time|teilzeit|minijob|temporary|befristet)\b")
_full, _part, _or = r"(?:full[\s_-]?time|voll(?:zeit)?)", r"(?:part[\s_-]?time|teil(?:zeit)?)", r"(?:[\s/|&,-]|or|oder|und|and)+"
FULL = re.compile(rf"(?i)\b(?:{_full}{_or}{_part}|{_part}{_or}{_full}|(?:permanent|unlimited|smart)\scontract)\b")       # "full-time or part-time" is fine
LANGUAGE = re.compile(r"(?i)\b(german|french|dutch|spanish|italian|polish|portuguese|turkish|japanese|korean|mandarin|arabic|swedish|danish|"
                      r"norwegian|finnish|czech)\b(?!y)")
UNSURE = re.compile(r"(?i)\b(qa|quality assurance|sdet|test(?:ing)?|validation|verification|security)\b")
TEST_WORK = re.compile(r"(?i)\b\d{1,2}\s*(?:\+|(?:-|–|to)\s*\d{1,2})?\s*\+?\s*(?:years?|yrs)\b(?:\s+of)?(?:\s+[\w-]+){0,2}?(?:\s+experience)?\s+(?:in|with|of|as an?)\s+(?:(?:software|manual|automated)\s+){0,2}"
                       r"(?:test(?:ing|er)?|test automation|automation testing|quality (?:engineering|assurance)|qa|sdet)\b")       # a test job under a normal title
TOP = re.compile(r"(?i)\b(staff|principal|head of|director|distinguished|fellow)\b")
SENIOR = re.compile(r"(?i)\b(senior|sr\.?|(?:team)?lead|teamleit\w*|architect|expert|iii|iv)\b")
MTS = re.compile(r"(?i)\bmembers? of (?:the )?technical staff\b|\bMTS\b")          # the normal engineer title at AI labs
BOTH = re.compile(r"(?i)\(\s*(?:senior|sr\.?)\s*\)|\b(?:senior|sr\.?)\s*/\s*(?:mid|junior|regular)|\b(?:mid|junior|regular)[\w-]*\s*/\s*(?:senior|sr)\b")
TITLE_YEARS = re.compile(r"(?i)(?<!\d)(\d{1,2})\s*(?:\+|(?:-|–|to)\s*\d{1,2})?\s*\+?\s*(?:years?|yrs|yoe)")
YEARS = re.compile(r"(?i)(?<![\d.])(\d{1,2})\)?\s*(?:\+|or more|(?:-|–|to|bis)\s*\d{1,2})?\s*\+?\s*(?:years?|yrs|jahre?n?)\b(?:\s*(?:of|in|as|previous|prior)\b[^.\n]{0,40}?"
                   r"(?:development|engineer)|[^.\n]{0,80}?(?:exper[ie]\w*|exp\b|working|building|developing|professional|hands-on|erfahrung|entwicklung))|"
                   r"(?:experience|exp\b|erfahrung)[^.\n]{0,30}?(?<!\d)(\d{1,2})\s*(?:(?:-|–|to|bis)\s*\d{1,2})?\s*\+?\s*(?:years|yrs|jahre)|"
                   r"(?<![\d.])(\d{1,2})\s*(?:\+|(?:-|–|to|bis)\s*\d{1,2}\s*\+?)\s*(?:years?|yrs|jahre)[),]{0,2}\s+(?:in|as|across|with(?!\s+us\b)|\w{3,}ing|"
                   r"of(?!\s+(?:\w+\s+){0,2}(?:innovation|success|growth|history|heritage|excellence|existence|service|trust|runway|funding|profit\w*)))\b"
                   r"(?!\s+(?:the\s+)?(?:market|business|making)\b)|"                # "5+ years in DevOps", "4+ years shipping ML systems"
                   r"(?:at least|minimum(?: of)?|mindestens)\s+(\d{1,2})\s*\+?\s*(?:years?|yrs|jahre)\b|"
                   r"^\W*(\d{1,2})\s*(?:\+|(?:-|–|to)\s*\d{1,2}\s*\+?)\s*(?:years?|yrs)\W*$")                       # Bosch India: "6 to 8 years" alone on a line
WITH_MASTER = re.compile(r"(?i)\bor\s+(?:(\d{1,2})\+?\s*(?:years?|yrs)?\b[^.;\n]{0,40}?\b(?:master|m\.?\s?sc?\b)|"
                         r"(?:an?\s+)?(?:master|m\.?\s?sc?\b)[^.;\n]{0,40}?(\d{1,2})\+?\s*(?:years?|yrs))")       # "5+ years, or 3 with a Master"
NUMBER = {w: str(i) for i, w in enumerate("one two three four five six seven eight nine ten".split(), 1)}
NOT_YOU = re.compile(r"(?i)\b(founded|for over|for more than|after (?:over |more than |every )?\d+|since \d{4}|our history|years old|anniversary|in business|contract|fixed[- ]term|"
                     r"befristet|(?:over|for|in) the (?:past|last)|we['’]ve|our team|the team (?:comprises|has|is|brings)|team of|(?<!as a )founders?|backed by|"
                     r"seit (?:über |mehr als |fast )?\d+|"
                     r"combined|we have|we bring)\b")
LV = r"fluent\w*|fluency|native|proficien\w+|excellent|very good|strong|[abc][12]|required|mandatory|must|(?:professional|business|advanced)\s+level"
DE = (r"(?:(?<!the )\bgerman\b(?!\W*speaking\s+(?:countr|market|region|customer|client|area|world|europe))(?=\W*(?:$|[\n.,;:()/&+|]|(?:and|or|und|is|are|at|as|"
      r"to|for|with|in|on|both|plus|will|required|mandatory|must|essential|preferred|language|skills?|speak\w*|proficien\w*|fluen\w*|knowledge|level|native|"
      r"written|spoken|oral|verbal|communicat\w*|[abc][12])\b))|\bgerman\s+language\b)")                      # the language, not "the German market"
GERMAN = re.compile(rf"(?i)\b(?:{LV})\b[^.;\n]{{0,45}}{DE}|{DE}[^.;\n]{{0,45}}\b(?:{LV})\b|"
                    r"\b(?:good|solid|professional|advanced|business|conversational|confident)(?:[\s,/-]+(?:and|level|fluent|working|command|knowledge|"
                    rf"understanding|skills?|proficiency|spoken|written|communication|in|of|the|english|both)){{0,6}}[\s,/-]+{DE}|"
                    r"deutsch(?!land)\w*[^.;\n]{0,45}(?:fließend|verhandlungssicher|sehr gut|\b[abc][12]\b|muttersprach|erforderlich)|"
                    r"(?:fließend|verhandlungssicher|sehr gute?|muttersprach)\w*[^.;\n]{0,35}deutsch(?!land)|"
                    r"\b(?:gut|sicher|solid|fundiert|exzellent|ausgezeichnet|hervorragend)e?[nrs]?\s+(?:[\w-]+\s+){0,3}deutsch(?:kenntnisse|-\s*und\s+englisch)|"
                    r"\b(?:in|of|both|speak|write|written|spoken)\s+(?:both\s+)?(?:english\s*(?:and|&)\s*german|german\s*(?:and|&)\s*english)\b"
                    r"(?!\s*(?:-|class|lesson|course|team|market|speaking|version|website|colleague))|"
                    r"\bauf\s+(?:englisch\s+und\s+(?:auf\s+)?deutsch|deutsch\s+und\s+(?:auf\s+)?englisch)\b|"
                    r"\b(?:auf|in)\s+(?:deutsch|englisch)(?:e[rn])?\s+(?:als|wie)\s+auch\s+(?:(?:auf|in)\s+)?(?:deutsch|englisch)(?:e[rn]\s+sprache)?\b")
OPTIONAL_WORD = re.compile(r"(?i)\b(plus(?!\s+(?:\w+\s+){0,3}(?:german|deutsch))|nice to have|advantage|bonus|not required|not a must|optional|beneficial|helpful|von vorteil|"
                           r"wünschenswert|willingness to learn|and/or|(?:or|oder) englis(?:h|ch)|englis(?:h|ch) (?:or|oder)|no german)\b")
SOFT = re.compile(r"(?i)\b(?:prefer\w*|ideal(?:ly)?(?!\W+(?:candidate|applicant|profile|person|fit))|desir\w*|welcome|asset|basic|nice|not (?:\w+ ){0,2}(?:required|mandatory|necessary|needed|requirement)|"
                  r"(?:isn|don|doesn)['’]t|do(?:es)? not|no need|nicht|kein\w*|idealerweise|grundkenntnisse)\b")
EXTRA = re.compile(r"(?i)^\W*(?:what w\w+ be |it['’]s (?:a )?|additional [\w &]*)?(?:nice[\s-]to[\s-]ha\w+|(?:good|great)[\s-]to[\s-]have|bonus|plus(?:es)?|"
                   r"optional|extra (?:credit|awesome|points?|skills?)|(?:ideal(?:ly)?|preferred|desir(?:able|ed))(?!\W+(?:candidate|applicant|profile|person|fit)\b)|advantage\w*|helpful|suggested|brownie|"
                   r"we['’]d love it if|von vorteil|wünschenswert|(?:nice|useful|interesting|good|great)\W+but not|useful(?=\W+(?:skills?|experience)\b|\W*$)|"
                   r"what(?:['’]s| is| we| you)?\s+(?:do |is |are |will )?(?:not|don['’]t|won['’]t|isn['’]t)\s+(?:\w+\s+)?(?:need|requir|necessary|expect|important|care|ask)\w*)\b")
HEAD = re.compile(r"(?i)^\W*(?:(?:about|additional|basic|benefits|compensation|contact|das|deine?|employment|how|important|interview|job|key|languages?|location|"
                  r"minimum|must|our|perks|qualifications|requirements?|required|responsibilities|salary|skills|the|unser\w*|was|we|what|who|why|wir|your)\b|"
                  r"(?:experience|education|anforderungen|aufgaben|profil)\W*$)")
GERMAN_WORD = re.compile(r"(?i)\b(und|der|die|das|mit|für|wir|sie|ein|eine|ist|dein|deine|bei|von|zu|im|auf)\b")
DEGREE = re.compile(r"(?i)(?<!scrum )(?<!ethercat )\b(master'?s?(?! data)|m\.?\s?sc\.?|phd|ph\.d\.?|doctorate)\b[^.;\n]{0,70}\b(required|must|mandatory|minimum|completed|"
                    r"abgeschlossen)\b|\b(required|must have|minimum|completed|abgeschlossene[sr]?)\b[^.;\n]{0,50}(?<!scrum )\b(master(?! data)|m\.?\s?sc|phd|ph\.d|doctorate)")
DEGREE_LINE = re.compile(r"(?i)^\W*(?!(?:our|we|the|founded|led|join)\b)(?:\w+\W+){0,4}?(?:(?:phd|ph\.d\.?|doctorate)(?=\s*(?:[/,(]|$|(?:degree|in|or|oder|from|with)\b))|"
                         r"(?<!scrum )master(?:['’]?s\b|abschluss|studium|-(?=\s|abschluss|studium)|\s+(?:degree|in|or|oder)\b)|m\.?\s?sc\b|(?-i:MS)\s+(?:degree|in|or)\b)")      # a line that begins with the degree
BACHELOR_OK = re.compile(r"(?i)bachelor|\bb\.?\s?sc\b|(?-i:\bB\.?\s?[ESA]\b)|\bb\.?\s?tech|\bno (?:phd|ph\.d|master)|pursuing|enrolled|student|or equivalent|"
                         r"vergleichbar|gleichwertig|\bor\s+(?:(?!phd|ph\.d|master|m\.?sc|doctorate)\w+\s+){0,2}(?:equivalent|comparable|similar|relevant|industry|practical|professional|work)\b")
PERMIT = re.compile(r"(?i)no (?:visa )?sponsorship|without (?:(?:the|need|for|any|current|or|future|now|in|employer|company|immigration|work|visa) )*sponsorship(?! for an? export)|"
                    r"(?:cannot|can['’]t|unable to|not able to|not eligible for|do(?:es)? not|don['’]t) (?:currently )?(?:offer |provide |support )?(?:(?:work )?visa |immigration )?sponsor\w*|"
                    r"(?:not|cannot|don['’]t) (?:currently )?(?:offer|provide|support) (?:any )?visa\b|sponsorship\W{1,3}(?:is |will )?(?:not |un)(?:be |currently )?"
                    r"(?:available|provided|offered|possible)|existing right to work|valid (?:\w+ )?work permit|(?:gültige|uneingeschränkte|unbefristete)[nrs]? arbeitserlaubnis|"
                    r"security clearance(?! requirements, affiliations)|sicherheitsüberprüfung(?!en)|"
                    r"citizen(?:ship)? (?:is )?required|must be an? (?:us|u\.s\.|eu|german|uk) citizen")


LANDS = {name.lower() for name in COUNTRY.values()} - {"malta"}          # "Malta, NY"
RIGHT = (r"(?:right[\s-]to[\s-]work|work(?:ing)?\s(?:permit|visa|authori[sz]ation|rights?)|authori[sz]ed\sto\swork|eligible\sto\swork|(?:able|entitled|permitted|allowed)\sto\s(?:legally\s)?work\s(?:in|within)\b)")
NEEDS = re.compile(rf"(?i)\b(?:must|need\sto|have\sto|required\sto|only\sconsider\w*)\b[^.;\n]{{0,80}}\b{RIGHT}")
ANYWHERE = re.compile(r"(?i)\b(?:in\s(?:the|that|this)\s(?:country|location)|proof\sof)\b")          # "authorized to work in the country in which they apply": every ad of some companies says it
IN_USA = re.compile(r"(?i)\b(?:in|within|to)\s(?:the\s)?(?-i:US|U\.S\.|USA|United States)")
HELP = re.compile(r"(?i)\bvisas?\b[^.;\n]{0,40}\b(?:sponsor\w*|support\w*|assist\w*|help)|\b(?:sponsor\w*|support\w*|assist\w*|help)\b[^.;\n]{0,40}\bvisas?\b|"
                  r"\brelocation\b[^.;\n]{0,30}\b(?:support|package|assist\w*|bonus|help|budget|allowance)|\b(?:support|help|assist\w*)\b[^.;\n]{0,30}\brelocat\w+")
NAMES = (r"(?:french|dutch|flemish|spanish|catalan|italian|polish|portuguese|swedish|danish|norwegian|finnish|czech|slovak|hungarian|romanian|bulgarian|greek|croatian|slovenian?|estonian|latvian|lithuanian|turkish|"
         r"arabic|hebrew|russian|ukrainian|mandarin|japanese|korean)")
LEVEL = r"(?:fluen\w*|native\w*|bilingual|mother[\s-]tongue|proficien\w+|speak\w*|(?:communicat\w+|language|verbal|written)\s+skills|[bc][12])"
OTHER = re.compile(rf"(?i)\b{LEVEL}\b[^.;\n]{{0,70}}\b{NAMES}\b(?!\s*(?:-|market|customer|client|team|compan|law|contract|sme|office|text|regulat|econom))|"
                   rf"\b{NAMES}\b[\s-]*(?:(?:and|or|&|/|,)\s*(?:english|{NAMES})\s*)?(?:language\s*)?\b{LEVEL}\b")
NO_NEED = re.compile(r"(?i)\b(plus|nice to have|advantage\w*|bonus|not (?:\w+ ){0,2}(?:required|a must|mandatory|necessary|needed)|optional|beneficial|helpful|prefer\w*|asset|desir\w*|ideal\w*|welcome|e\.g|for example|such as|"
                     r"or english|english or|(?:other|additional|another|more|second)\b[^.\n]{0,25}\blanguages?)\b")
ENGLISH_WORD = re.compile(r"(?i)\b(the|and|to|of|for|with|you|we|our|is|are|on|your|will|or|that|have|at|by|in|as|be)\b")


STRICT = re.compile(r"(?i)\b(?:not|no|unable|cannot|can['’]t|won['’]t|without|never|nor|neither|exclusively|only)\b[^.;\n]{0,250}\bsponsor(?:ship|ing|s|ed)?\b(?! by)|\bsponsor\w*\b[^.;\n]{0,40}\b(?:not|un)\s?(?:be\s|currently\s)?(?:available|offered|provided|possible|supported)|"
                    r"\bsponsorship(?: available| offered| provided)?\s*[:?-]\s*(?:no|not|none|n/a)\b|\b(?:only|limited to)\b[^.;\n]{0,90}\b(?:authori[sz]ed to work|right to work|work authori[sz]ation)\b|\b(?:permanent|unrestricted|indefinite)\s(?:US\s)?(?:work authori[sz]ation|right to work)|"
                    r"^\W*(?:currently |legally )?authori[sz]ed to work in\b|\bUS (?:citizens?(?:hip)?|persons?|nationals)\b|\b(?:must|require[sd]?|requirement|only|need|eligib\w+|able to|ability to|obtain|maintain|hold|active|current)\b[^.;\n]{0,90}\b(?:citizenship|clearance|green card|permanent resident)|"
                    r"\b(?:citizenship|clearance|permanent residents?)\b[^.;\n]{0,60}\b(?:required|only|must|is a requirement)\b|\bITAR\b|International Traffic in Arms|\bTS/SCI\b|\bpolygraph\b")
EQUAL = re.compile(r"(?i)\bregardless\b|discriminat|without regard|\brace\b|protected (?:by|class|vet|char)|equal (?:opp|emp)|\bexecutive sponsor")      # "without regard to citizenship"


def visa(text, strict=False):
    """"no" = the ad refuses a visa or asks for the right to work, "help" = it offers help, "" = it says nothing. strict: a job in the USA or
    another country of WORLD, so what it says about the USA counts, and so do citizenship and clearance"""
    said = ""
    if strict:
        text = re.sub(r"\bU\.\s?S\.(?:\s?A\.)?", "US", re.sub(r"[*_]+", "", text))
        text = re.sub(r"(?im)^\W*(?:visa |work )*sponsorship\W{0,3}:\s*\n\s*(?!\s|yes|no|none|n/a|available|we\b)", "\n", text)           # a heading without an answer
        text = re.sub(r"(?i)(sponsorship\W{0,3}:)\s*\n\s*", r"\1 ", text)           # the answer stands on the next line
    for line in re.split(r"\n|(?<=[.!?])\s+", text):
        no = PERMIT.search(line)
        if strict and STRICT.search(line) and not EQUAL.search(line):
            return "no"
        if IN_USA.search(line) and not strict:                                  # "no visa candidates in the US" says nothing about London
            continue
        if no and not re.search(r"(?i)clearance|citizen|sicherheit", no.group(0)) or NEEDS.search(line) and not ANYWHERE.search(line):
            return "no"
        if HELP.search(line) and not re.search(r"(?i)\b(?:not|without|no|may include)\b", line):
            said = "help"
    return said


def language(need):
    """Does the ad ask for a language that is neither English nor German? `need`: the ad without its optional part"""
    return any((m := OTHER.search(x)) and not NO_NEED.search(x[max(0, m.start() - 70):m.end() + 70]) for x in re.split(r"\n|(?<=[.!?;])\s+", need))


def clean(s):
    s = html.unescape(html.unescape(s or ""))
    return re.sub(r"<[^<>]+>", " ", re.sub(r"<(?:br|/?(?:p|li|ul|ol|h\d|div|tr)\b)[^<>]*>", "\n", s))              # one line per item: musts() needs the headings


def vague(where):
    """No place is named at all: "Remote", "Headquarter", "N/A"."""
    return all(NO_PLACE.fullmatch(x) for x in re.split(r"[;,|]", where))


# American towns with a German or Indian name: "Berlin, CT", "Hamburg, NY, United States", "Bremen, IN, USA", "Delhi, Louisiana"
STATES = ("Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|"
          "Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|"
          "Tennessee|Texas|Utah|Vermont|Virginia|West Virginia|Wisconsin|Wyoming")                         # not New York and Washington: "Berlin, New York" names two cities
STATE_CODES = "AL AK AZ AR CA CO CT FL GA HI ID IL IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split()       # without DE and IN
INDIAN_TOO = {"TN", "GA", "OR", "CT", "AR", "MN", "LA", "UT"}                                              # "Chennai, TN" is India
USA = r"(?:United States(?: of America)?|USA|U\.S\.A?\.?|(?-i:US))"
LAND_NAME = re.compile(r"(?i)\b(?:germany|deutschland|india)\b")


def american(codes):
    state = rf"(?:(?-i:{'|'.join(codes)})|{STATES})"
    return re.compile(rf"(?i)(?P<town>[^,;|/]+),\s*(?:{state}(?:\s*,\s*{USA})?|(?-i:DE|IN)\s*,\s*{USA}|{USA})(?=\s*(?:[,;|/()]|\d|$))")


US_DE, US_IN = american(STATE_CODES), american([c for c in STATE_CODES if c not in INDIAN_TOO])
# the rest of the EU, Norway, Iceland, Switzerland, the United Kingdom and the Emirates: "AB", on the page only under its own filter. Written without accents
ABROAD = re.compile(r"(?i)\b(?:(?P<UK>united kingdom|great britain|(?<!new )england|scotland|northern ireland|(?<!south )wales|(?-i:UK|GB|GBR)|(?<!new )london|edinburgh|glasgow|manchester|birmingham|bristol|leeds|oxford|"
                    r"belfast|cardiff)|(?P<NL>netherlands|holland|amsterdam|rotterdam|the hague|den haag|eindhoven|utrecht|delft)|ireland|dublin|cork|galway|limerick|switzerland|schweiz|suisse|zurich|geneva|geneve|lausanne|basel|"
                    r"zug|lugano|poland|polska|warsaw|warszawa|krakow|cracow|wroclaw|gdansk|poznan|katowice|lodz|estonia|tallinn|tartu|latvia|riga|lithuania|vilnius|kaunas|austria|osterreich|vienna|wien|graz|linz|salzburg|"
                    r"innsbruck|sweden|stockholm|gothenburg|goteborg|malmo|lund|denmark|copenhagen|kobenhavn|aarhus|norway|oslo|bergen|trondheim|finland|helsinki|espoo|tampere|iceland|reykjavik|spain|espana|madrid|barcelona|"
                    r"valencia|malaga|portugal|lisbon|lisboa|porto(?!\s+(?:alegre|velho|seguro))|braga|france|paris|lyon|toulouse|grenoble|nantes|lille|bordeaux|sophia antipolis|italy|italia|milan|milano|rome|turin|torino|"
                    r"bologna|belgium|brussels|ghent|antwerp|leuven|luxembourg|czechia|czech republic|prague|praha|brno|slovakia|bratislava|hungary|budapest|romania|bucharest|cluj|iasi|timisoara|bulgaria|sofia|croatia|zagreb|"
                    r"slovenia|ljubljana|greece|athens|cyprus|limassol|nicosia|malta|united arab emirates|(?-i:UAE)|dubai|abu dhabi)\b")
US_AB = american(STATE_CODES + ["IN"])                           # "Warsaw, IN"
CANADA = re.compile(r"(?i)[^,;|/]+,\s*(?:ontario|quebec|british columbia|alberta|(?-i:ON|BC|QC|AB))\b")       # "London, Ontario"


def flat(where):
    """The places without American and Canadian towns, without accents"""
    x = CANADA.sub(" ", US_AB.sub(lambda m: m.group(0) if m.group("town").strip().lower() in LANDS else " ", where)).translate(str.maketrans("łŁøØ", "lLoO"))
    return "".join(c for c in unicodedata.normalize("NFKD", x) if not unicodedata.combining(c))


def abroad(where):
    x = flat(where)
    return ABROAD.search(x) or ABROAD.search(re.sub(r"(?i)(?<=[aou])e", "", x))


# countries outside Europe and India: "WW", on the page only under its own filter and only with a sign that a visa is possible
FAR = ("AB", "WW")
WORLD = {"US": "USA", "CA": "Canada", "AU": "Australia", "NZ": "New Zealand", "SG": "Singapore", "JP": "Japan", "KR": "South Korea", "HK": "Hong Kong", "TW": "Taiwan", "MY": "Malaysia"}
CANADIAN = re.compile(r"(?i)\b(?:canada|toronto|montreal|ottawa|calgary|edmonton|winnipeg|mississauga|markham|vancouver(?!,?\s*(?:wa|washington)\b)|(?:waterloo|kitchener|london|burnaby|victoria|halifax|kanata),\s*(?:ontario|(?-i:ON|BC|NS|CA))|"
                      r"british columbia|quebec|alberta|manitoba|saskatchewan|nova scotia|ontario(?!,?\s*(?:ca|california|oregon|or)\b)|(?-i:CAN))\b|,\s*(?-i:ON|BC|QC|AB)\b")
ELSEWHERE = re.compile(r"(?i)\b(?:costa rica|mexico(?<!new mexico)|colombia|bogota|medellin|argentina|buenos aires|brazil|brasil|chile|peru|lima|uruguay|panama|israel|tel[ -]aviv|haifa|jerusalem|herzliya|morocco|casablanca|rabat|tunisia|tunis|"
                       r"indonesia|jakarta|moldova|chisinau|tbilisi|batumi|albania|tirana|china|philippines|manila|vietnam|thailand|pakistan|saudi arabia|egypt|nigeria|kenya|south africa|turkey|serbia|north korea)\b")
THERE = {"NZ": r"new zealand|aotearoa|auckland|wellington|christchurch|(?-i:NZ|NZL)", "SG": r"singapore|(?-i:SG|SGP)", "HK": r"hong kong|(?-i:HK|HKG)", "TW": r"taiwan|taipei|hsinchu|taichung|tainan|kaohsiung|(?-i:TWN)",
         "JP": r"japan|tokyo|osaka|kyoto|yokohama|nagoya|fukuoka|(?-i:JP|JPN)", "KR": r"korea|seoul|pangyo|seongnam|busan|(?-i:KR|KOR)", "MY": r"malaysia|kuala lumpur|penang|cyberjaya|petaling jaya|selangor|johor|(?-i:MYS)",
         "AU": r"australia|sydney|melbourne|brisbane|canberra|adelaide|perth|new south wales|queensland|(?-i:NSW|AUS)",
         "US": rf"united states|(?-i:USA?)|{STATES}|new york|(?-i:NYC)|washington|san francisco|bay area|silicon valley|los angeles|san diego|san jose|san mateo|palo alto|mountain view|menlo park|sunnyvale|santa clara|santa monica|cupertino|redwood city|"
               r"foster city|fremont|pleasanton|irvine|seattle|bellevue|redmond|kirkland|boston|chicago|austin|dallas|plano|houston|denver|boulder|atlanta|miami|tampa|orlando|philadelphia|pittsburgh|raleigh|durham|charlotte|"
               r"phoenix|scottsdale|tempe|portland|salt lake city|minneapolis|detroit|nashville|jersey city|arlington|reston|mclean|brooklyn|manhattan"}
THERE = {land: re.compile(rf"(?i)\b(?:{names})\b") for land, names in THERE.items()}
AMERICAN = american(STATE_CODES + ["IN", "DE"])
US_CODE = re.compile(rf"^\W*(?-i:US|USA)\b|(?<=[\s,(-])(?-i:{'|'.join(STATE_CODES)})(?=\W+\d{{5}}|\W*$)")
AWAY = re.compile(r"(?i)\b(?:fully|100%?|remote(?:ly)?|home[\s-]?(?:office|based)?|virtual|anywhere|work from home|distributed|nationwide|only|based|within|in|the|or|of|america)\b")


def world(where):
    """Codes of WORLD in the order of the places. Remote alone never counts: it is for people who live there already."""
    out, whole, home = [], [], False
    for x in re.split(r"[;|]", where):
        x = "".join(c for c in unicodedata.normalize("NFKD", x) if not unicodedata.combining(c)).strip()
        if vague(x) or re.match(r"(?i)\W*(?:fully |100%? )?(?:remote|home|virtual|anywhere)", x):
            home = home or bool(x)
            continue
        if ELSEWHERE.search(x):
            continue
        land = ("CA" if CANADIAN.search(x) else "US" if AMERICAN.search(x + " ") else next((c for c, rule in THERE.items() if rule.search(x)), None) or ("US" if US_CODE.search(x) else None))
        if land:
            bare = land in ("US", "CA", "AU") and re.fullmatch(r"(?i)\W*(?:united states|usa?|u\.s\.a?\.?|canada|australia)?\W*", AWAY.sub(" ", x))
            home = home or bool(bare and AWAY.search(re.sub(r"(?i)\bof america\b", "", x)))
            (whole if bare else out).append(land)
    return list(dict.fromkeys(out or ([] if home else whole)))           # "Remote ; United States" names no town


def place(where, country="", home=""):
    """DE, IN, EU (remote, open to Europe), AB (rest of Europe), WW (countries of WORLD) or None. `where` is free text, `country` a real country field, `home` where the
    company sits (DE, IN, or EU = "Remote" means all of Europe): it counts only when no place is named at all."""
    where = f"{where} ; {COUNTRY.get(str(country).lower(), country)}"
    if vague(where):
        return home if home in ("DE", "IN", "EU") else None
    away = lambda rule: rule.sub(lambda m: m.group(0) if LAND_NAME.search(m.group("town")) else " ", where)
    german, indian = away(US_DE), away(US_IN)
    plain = "".join(c for c in unicodedata.normalize("NFKD", german) if not unicodedata.combining(c))
    plain = re.sub(r"(?i)(?<=[aou])e", "", plain)
    return ("DE" if GERMANY.search(f"{german} ; {plain}") else "IN" if INDIA.search(indian)
            else "EU" if REMOTE_EU.search(where) or any(WIDE.fullmatch(x) for x in re.split(r"[;|]", where))      # "Europe" alone means remote
            else "AB" if abroad(where) else "WW" if world(where) else None)


def named(p, title, company=""):
    """Languages and platforms named in a title -> proof in the kit, 0 = not owned. The company's own name does not count."""
    return {n: p["proof"].get(p["own"].get(words(n)), 0) for n in {m.lower() for m in NAMED.findall(title)} - set(words(company))}


def title_out(p, t, company=""):
    """Why a title is dropped, or None. Every reason is stored."""
    t = CITY_END.sub("", GENDER.sub(" ", t)).strip()
    code = named(p, t, company)
    proven = any(s in p["tech"] and p["proof"][s] >= 0.7 for s in found(p, t)[0])     # "Kafka Engineer": a new tool in the kit opens new titles
    foreign = [x for x in LANGUAGE.findall(t) if x.lower() != "german" or LEVELS.index(p["german"]) < LEVELS.index("b2")]
    before = re.split(r"(?i)engineer|develop|entwickl|ingenieur|scientist|archite[ck]t|technical staff", t, maxsplit=1)[0]
    return ("student" if STUDENT.search(t) else "contract" if CONTRACT.search(FULL.sub(" ", t))
            else "title" if OUT.search(t) or AREA.search(before) or not (CORE.search(t) or (code or proven) and ROLE.search(t))
            else "other technology" if code and not any(code.values()) and not NEAR & set(code)
            else "spoken language" if foreign else None)


def musts(text):
    """The ad without its optional part ("Nice to have", "Preferred qualifications"). There a line counts only when it says "required" or "at least" itself."""
    out, optional = [], False
    for line in text.split("\n"):
        end = re.search(r"(?i)\b(?:have|for|us|work|points|skills|qualifications)\.\s*$", line)       # "Bonus points if you have."
        if 0 < len(line.split()) <= 8 and not re.search(r"[,;]\s*$|:\s*\S" + ("" if end else r"|\.\s*$"), line):          # looks like a heading
            optional = bool(EXTRA.search(line)) or optional and not (HEAD.search(line) or re.search(r"[:?]\W*$", line))
        if not (optional or EXTRA.search(line)) or re.search(r"(?i)\b(required|must|mandatory|erforderlich|at least|minimum)\b", line):
            out.append(line)
    return re.sub(r"(?i)\b(mind?|ca|inkl|bzw)\.", r"\1", "\n".join(out))             # "Deutsch (mind. C1)": no end of a sentence


def years_asked(title, text, master=False):
    m = TITLE_YEARS.search(title)
    if m:
        return int(m.group(1))                                   # years in the title win over the text
    text = re.sub(rf"(?i)\b({'|'.join(NUMBER)})\b(?=(?:\s*(?:-|–|to)\s*\w+|\s+or\s+more)?\s*\+?\s*(?:years|yrs)\b)", lambda m: NUMBER[m[1].lower()], text)
    asked = []
    for s in re.split(r"[\n;•]+|(?<=[.!?])\s+", text):
        less = WITH_MASTER.search(s) if master else None
        asked += [] if NOT_YOU.search(s) else [less.groups()] if less else YEARS.findall(s)
    return max([y for y in (int("".join(x or "" for x in hit)) for hit in asked) if 0 < y <= 15], default=None)       # one group per hit is filled


def demanded(p, text, m):
    """Is this match of GERMAN a real demand? Looks at its own sentence only, up to 60 signs before and 100 after."""
    near = (re.split(r"[.;!?]\s|\n", text[max(0, m.start() - 60):m.start()])[-1] + m.group(0)
            + re.split(r"[.;!?](?:\s|$)|\n", text[m.end():m.end() + 100])[0])
    near = re.sub(r"(?i)\((?![^()]*(?:german|deutsch|\b[abc][12]\b))(?=[^()]*(?:language|sprache))[^()]*(?:\)|$)", " ", near)       # "(additional languages are a plus)" decides nothing
    level = re.search(r"(?i)\b[abc][12]\b", near)
    parts = [x for x in re.split(r"[,;.()]", near) if re.search(r"(?i)german|deutsch", x)]
    if level and LEVELS.index(level.group(0).lower()) <= LEVELS.index(p["german"]) or any(SOFT.search(x) or OPTIONAL_WORD.search(x) for x in parts):
        return False                                             # "Fluent German required, French is a plus" stays a demand
    return not OPTIONAL_WORD.search(near) or any(re.search(r"(?i)\b(?:required|must|mandatory|essential|erforderlich)\b", x) for x in parts)


def score(p, own, gap):
    w = lambda t: max(0.0, math.log((p["n"] + 1) / (p["df"][t] + 0.5)))               # rare skills weigh more
    return round(100 * sum(w(s) * p["proof"][s] for s in own) / (sum(w(s) for s in own | gap) + 6))


def in_german(text):
    return len(GERMAN_WORD.findall(text)) > 0.06 * len(text.split())


def judge(p, title, text, where, company=""):
    """-> verdict, score, reasons, skills owned, tools missing. Verdict: good fit | gap | unsure | long shot."""
    text = re.sub(r"[^\S\n]+", " ", re.sub("[\u200b-\u200d\u2060\ufeff\xad]", "", text))       # no-break and zero-width spaces hide words from the patterns
    own, gap = found(p, text)
    points, block, small = score(p, own, gap), [], []
    if len(text.split()) < 80:
        return "unsure", points, ["too little text"], own, gap
    need = musts(text)
    asked, wished = years_asked(title, need, p["master"]), years_asked(title, text, p["master"])
    if asked and asked > p["years"]:
        (block if asked - p["years"] >= 2.5 else small).append(f"{asked}+ years")
    elif wished and wished - p["years"] >= 2.5:                  # "Ideally 8+ years"
        small.append(f"{wished}+ years wished")
    level = re.sub(r"(?i)\b(senior|sr\.?)\s*/\s*staff\b", "Senior", MTS.sub(" ", title))         # "Senior/Staff" is open to both
    if TOP.search(level):
        block.append("top level")
    elif SENIOR.search(level) and not BOTH.search(level) and not asked:
        small.append("senior, no years named")
    if LEVELS.index(p["german"]) < LEVELS.index("b2"):
        if any(demanded(p, need, m) for m in GERMAN.finditer(need)):
            block.append("German required")
        elif in_german(text):
            small.append("ad in German")
    degrees = [x for x in need.split("\n") if (DEGREE.search(x) or DEGREE_LINE.match(x)) and not (OPTIONAL_WORD.search(x) or SOFT.search(x) or BACHELOR_OK.search(x))]
    if any(not re.search(r"(?i)\bmaster|\bm\.?\s?sc?\b", x) for x in degrees):       # "Master or PhD" asks for a Master
        block.append("PhD")
    elif degrees and not p["master"]:
        small.append("completed Master")
    off = {"clearance": r"\b(?:no|not|without)\b[^.\n]*$", "right to work": r"\b(?:other countr(?:y|ies)|outside)\b[^.\n]*$",      # "does not require a security clearance"
           "work permit": r"\b(?:help|support|assist|get|obtain|apply)\w*\b[^.\n]*$"}
    told = [x for m in PERMIT.finditer(text) for x in [m.group(0).lower()]
            if not any(k in x and re.search("(?i)" + v, text[max(0, m.start() - 60):m.start()]) for k, v in off.items())]
    secret = [x for x in told if re.search(r"clearance|citizen|sicherheit", x)]
    if secret:
        block.append(secret[0])
    elif told and p["permit"] and where not in ("IN", *FAR):
        small.append("no visa sponsorship")
    if where in FAR:
        block += ["no visa"] if p["permit"] and visa(text, where == "WW") == "no" else []
        block += ["ad not in English"] if len(ENGLISH_WORD.findall(text)) < 0.12 * len(text.split()) else ["another language required"] if language(need) else []
    in_title, in_name = (f" {' '.join(words(x))} " for x in (title, company))
    missing = {n.lower() for t, n in p["tools"].items() if f" {' '.join(t)} " in in_title and f" {' '.join(t)} " not in in_name}
    missing = sorted(missing | {n for n, proof in named(p, title, company).items() if proof < 0.7})
    if missing:
        small.append("title names " + ", ".join(missing))
    if block or len(small) > 2:
        return "long shot", points, block + small, own, gap
    if UNSURE.search(title) or TEST_WORK.search(need):
        return "unsure", points, ["test or security role"] + small, own, gap
    if sum(p["proof"][s] == 1 and p["df"][s] <= 0.8 * p["n"] for s in own) < 5:       # a word in over 80% of ads proves nothing
        return "unsure", points, ["few proven skills"] + small, own, gap
    return "gap" if small else "good fit", points, small, own, gap


SEX = r"(?:(?:all\s)?genders?|gn|[mwfdxi*]|div\w*|non-binary|human|mensch)"
GENDER = re.compile(rf"(?i)[(\[]\s*{SEX}(?:[/|,.;:&*\s-]*{SEX})*\s*[)\]]|(?<!\w)[mwfd]\s*/\s*[mwfd](?:\s*/\s*[dxi*])?(?!\w)|\ball genders\b")
CITY = (r"(?:berlin|munich|münchen|hamburg|cologne|köln|frankfurt|stuttgart|pune|bengaluru|bangalore|hyderabad|gurgaon|gurugram|noida|mumbai|"
        r"chennai|germany|deutschland|india|europe|emea|eu|remote|hybrid|london|dublin|cork|zurich|zürich|geneva|lausanne|basel|zug|amsterdam|rotterdam|eindhoven|utrecht|warsaw|krakow|kraków|cracow|wroclaw|wrocław|gdansk|gdańsk|tallinn|riga|vilnius|kaunas|vienna|stockholm|gothenburg|copenhagen|aarhus|oslo|helsinki|madrid|barcelona|valencia|malaga|lisbon|porto|paris|lyon|milan|rome|brussels|ghent|luxembourg|prague|brno|bratislava|budapest|bucharest|cluj|sofia|zagreb|ljubljana|athens|limassol|nicosia|dubai|abu dhabi|uk|united kingdom|ireland|switzerland|netherlands|poland|estonia|latvia|lithuania|austria|sweden|denmark|norway|finland|spain|portugal|france|italy|belgium|czechia|hungary|romania|bulgaria|greece|cyprus|uae)")
CITY_END = re.compile(rf"(?i)(?:\s[-–|@]|[,(\[])\s*{CITY}(?:[\s,/(&|)\]-]+{CITY})*[\s)\]]*$")


def same_job(where, company, title):
    """One key for the same job in several cities. "(m/w/d)" and a city at the end do not count, "(Platform)" does."""
    t = CITY_END.sub("", GENDER.sub(" ", title))
    return where, re.sub(r"\W+", "", company.lower()), re.sub(r"[^\w+#]+", " ", t.lower()).strip()
