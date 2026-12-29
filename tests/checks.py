#!/usr/bin/env python3
"""Checks for radar/core.py with a kit (zip or folder). No network, writes only a temporary folder.
  python3 checks.py KIT.zip rules          titles, places, grouping, requirements
  python3 checks.py KIT.zip damaged 1/2    42 damaged or changed kits (1/2 and 2/2 can run in parallel)
  python3 checks.py KIT.zip slim           reduced kit and profile.json: nothing lost, no personal data
  python3 checks.py KIT.zip replay 1/4     every old version of the kit in its real order (1/4 to 4/4 can run in parallel)"""
import io, itertools, pathlib, re, sys, tempfile, zipfile
import yaml
from radar import core as r

KIT = r.read_kit(sys.argv[1])
P = r.profile(KIT)
PART = [int(x) for x in (sys.argv[3] if len(sys.argv) > 3 else "1/1").split("/")]
SOMEONE = {**P, "years": 3.0, "german": "a2", "permit": True, "master": False}     # a made-up person: results do not depend on the kit or the date

PLACES = [  # free text, country field, home country -> expected
    ("Remote", "", "DE", "DE"), ("Headquarter", "", "DE", "DE"), ("", "", "DE", "DE"), ("N/A", "", "DE", "DE"), ("Remote", "", "-", None), ("Remote", "", "IN", "IN"),
    ("Remote ; ", "", "DE", "DE"), ("Remote", "US", "DE", None), ("Rio de Janeiro", "", "DE", None), ("Pas-de-Calais, France", "", "DE", "AB"), ("In-Office", "", "-", None),
    ("Hybrid ; Munich, Germany", "", "-", "DE"), ("Remote", "", "EU", "EU"), ("EMEA ; ", "", "-", "EU"), ("Europe or US", "", "-", "EU"), ("Remote ; Europe ; Switzerland", "", "-", "EU"),
    ("Novi Sad, Serbia, EMEA", "", "-", None), ("London ; Southern Europe", "", "-", "AB"), ("Global Office, Dublin", "", "-", "AB"), ("Muenchen", "", "-", "DE"), ("Würzburg", "", "-", "DE"),
    ("Remote in the US", "", "DE", None), ("Evansville, IN", "", "DE", "WW"), ("Wilmington, DE", "", "DE", "WW"), ("Remote - IN; Remote - MI", "", "-", None),
    ("Mohali, IND", "", "-", "IN"), ("IND Remote", "", "-", "IN"), ("Bengaluru", "in", "-", "IN"), ("Mannheim", "de", "-", "DE"), ("Kleinkleckersdorf", "de", "-", "DE"),
    ("Vijaywada, Andhra Pradesh", "", "-", "IN"), ("Gift City", "", "-", "IN"), ("Remote - EMEA", "", "-", "EU"), ("Home based - Worldwide", "", "-", "EU"),
    ("Europe (Remote)", "", "-", "EU"), ("Remote Globally", "", "-", "EU"), ("Wroclaw", "", "DE", "AB"), ("Malmö", "", "DE", "AB"), ("London, UK ; Berlin, DE", "", "-", "DE"),
    ("Berlin; Bengaluru", "", "-", "DE"), ("Remote, Germany", "", "-", "DE"), ("Hybrid", "", "DE", "DE"), ("Remote", "DE", "-", "DE"), ("Lahore, Punjab, Pakistan", "", "-", None),
    ("Indianapolis", "", "-", None), ("Indiana", "", "-", "WW"), ("Surat Thani", "", "-", None), ("Remote Europe", "", "-", "EU"), ("Remote (Germany)", "", "-", "DE"),
    ("Fully Remote", "", "DE", "DE"), ("Remote / Hybrid", "", "DE", "DE"), ("Remote-first", "", "DE", "DE"), ("HQ / Remote", "", "DE", "DE")]
PLACES += [(x, "", "-", want) for want, texts in {                 # American towns with a German or Indian name
    "WW": ["Berlin, CT, United States", "Berlin, Connecticut", "Dresden, OH", "Bremen, IN, United States", "Berlin, MD (Hybrid)", "Berlin, CT 06037",
         "New Berlin, United States", "Delhi, NY, USA", "Delhi, Louisiana"],
    "DE": ["New York ; Berlin", "Berlin, New York", "San Francisco, CA; Berlin", "Austin, TX, Berlin", "Munich, DE", "Germany, United States",
         "Berlin, Germany, United States", "Berlin, Germany | Atlanta, GA"],
    "IN": ["Chennai, TN", "Goa, GA", "Bhubaneswar, OR", "Bangalore, IN", "Sunnyvale, CA; Bengaluru, KA", "India, United States"]}.items() for x in texts]
PLACES += [(x, "", "-", want) for want, texts in {                 # the rest of Europe and the Emirates, and towns of the same name far away
    "AB": ["London", "London, England, United Kingdom", "London, UK ; New York, NY", "Zürich", "Kraków, Poland", "Göteborg", "Łódź", "Genève", "Cluj-Napoca, Romania", "Dubai - United Arab Emirates", "Abu Dhabi", "Remote, UK", "Remote - Poland",
           "Remote ; United Kingdom", "Vienna, Austria", "Oxford", "EMEA - London", "Copenhagen ; Remote", "Porto, Portugal"],
    "WW": ["London, Ontario", "London, ON, Canada", "Dublin, OH", "Dublin, Ohio, United States", "Dublin, CA", "Warsaw, IN", "Athens, GA", "Manchester, NH", "Birmingham, AL", "Sydney, New South Wales", "Paris, TX", "Vienna, VA", "Bergen County, NJ", "Malta, NY"],
    None: ["New London", "Porto Alegre, Brazil", "New England", "Istanbul", "IT"],
    "DE": ["London ; Berlin, Germany", "Berlin or London"], "IN": ["London ; Bengaluru"], "EU": ["London ; Remote, Europe"]}.items() for x in texts]
PLACES += [("Derby", "gb", "-", "AB"), ("Al Quoz", "ae", "-", "AB"), ("Remote", "PL", "-", "AB"), ("Springfield", "us", "-", "WW"), ("Remote", "us", "-", None)]
TITLES = {  # expected reason -> titles
    None: "Backend Engineer ; AI Deployment Strategist ; Robot Learning Engineer ; Engineer II ; Senior Engineer ; Member of Technical Staff, Inference ; Platform Engineer Go/Java ; "
          "Rust Developer ; C# / .NET Developer ; C++ Software Engineer ; Kotlin Backend Engineer ; Junior Kotlin / Java Software Engineer - Custody ; Softwareentwickler (m/w/d) ; "
          "KI-Entwickler ; Data Scientist ; Research Engineer, Agents ; Senior Engineer, IAM- Cloud SRE and DevSecOps ; Data and Applied Science Expert (f/m/d) ; Web Developer ; "
          "ML Researcher - Digital Twin ; Senior Growth Engineer, Acquisitions ; Security Engineer (Product Security) ; Senior Quality Assurance Engineer ; Backend Engineer (PHP/Go) ; "
          "Forward Deployed Engineer ; Founding Engineer ; Oracle Database Developer ; Mobile Engineer (React Native) ; Site Reliability Engineer ; Solutions Engineer ; MTS - Storage ; "
          "Analytics Engineer ; Full-Stack Developer (Angular) ; SDE-2 ; Applied Scientist II ; DevOps Engineer ; Entwickler Python ; Software Quality Engineer ; Kafka Engineer ; "
          "Senior Expert/ Senior Developer ; Hackers wanted – Software Engineers ; Kubernetes Engineer ; ETL Developer ; Architect, Machine Learning Platform ; Site Reliablity Engineer ; "
          "Senior Decision Scientist ; Identity Engineer ; Engineer II Backend (Quick Commerce - Content) ; System Engineer (m/w/d) für Azure Virtual Desktop ; Test Engineer ; "
          "SDE II ; SWE II ; SDET II ; Senior Engineer (m/w/d) ; Senior Engineer - Berlin ; Softwareingenieur ; Webentwickler ; Anwendungsentwickler Java ; Softwarearchitekt ; KI-Ingenieur ; "
          "Senior SRE ; DevOps Lead ; AWS DevOps Support ; Software Engineer, Sales Platform ; Softwareentwickler - HR-Systeme ; Senior Decision Scientist (Sales & RevOps) ; "
          "Tech Lead ; Lead Developer, Storage ; Senior Java Backend ; Full Stack ; Engineering, Agent Harness ; Engineering, Product ; Development Expert - Java & BTP ; Deployment Strategist II ; "
          "Software Engineer in Hardware Infrastructure ; Backend Engineer, Embedded Finance ; Low Latency Developer ; Context Engineer ; "
          "DevOps-Ingenieur ; Software Engineer - Unity Catalog ; Data Engineer (m/w/d) Vollzeit/Teilzeit ; Backend Engineer (full-time or part-time) ; Backend Engineer, permanent contract ; Software Engineer, Talent Platform",
    "title": "Sales Engineer ; Go-to-Market Engineer ; Go To Market Engineer ; Mechanical Engineer, Product ; Support Engineer ; Product Manager ; Principal Platform Engineer ; Embedded Software Engineer ; "
             "Kernel Engineer ; PLC Automation Engineer ; Head of Engineering ; Field Application Engineer ; Customer Success Engineer ; Quality Engineer ; Food Developer ; Welding Engineer ; "
             "Hardware Test Engineer ; Emb C++ Linux Developer ; Silicon Validation Engineer ; Embedded AI Engineer ; Data Center Design Engineer ; Engineering Lead ; Business Development Expert ; "
             "Manufacturing Systems Engineer ; Channel Sales Engineer - Cloud ; Account Solutions Engineer ; Legal Engineer ; Launch Operations Engineer ; RF Engineer ; Senior Engineer Quality Management System ; CAD Design Engineer -Thermal Control System ; Talent Partner, Product & Engineering",
    "other technology": "iOS Engineer ; Android Developer ; PHP Developer ; Ruby on Rails Engineer ; ABAP Developer ; Salesforce Developer ; Sr. Software Engineer - MSFT Dynamics ; SAP Developer",
    "student": "Working Student Data Engineer ; Software Engineering Intern ; Werkstudent (f/m/d) Software", "contract": "Freelance Python Developer ; Backend Engineer (part-time)",
    "spoken language": "Senior Solutions Engineer (German Speaking) ; Solutions Engineer, French"}
SAME = ["Backend Engineer", "Backend Engineer (m/w/d)", "Backend Engineer (f/m/d) - Berlin", "Backend Engineer (all genders)", "Backend Engineer (gn)", "Backend Engineer m/w/d", "Backend Engineer (Mensch)",
        "Backend Engineer (m,f,d)", "Backend Engineer (f/m/non-binary)", "Backend Engineer | Munich", "Backend Engineer - Pune, India", "Backend Engineer (Berlin)", "Backend Engineer - Berlin, Germany (Hybrid)"]
DIFFERENT = ["Backend Engineer", "Backend Engineer (Platform)", "Backend Engineer (Payments)", "Backend Engineer - Remote Execution", "C++ Engineer", "C# Engineer", "Engineer II", "Engineer III"]
ADS = [  # title, line in the ad, place -> expected verdict for SOMEONE
    ("Software Engineer", "3+ years of experience in software development", "DE", "good fit"), ("Software Engineer", "5+ years of professional experience", "DE", "gap"),
    ("Software Engineer", "At least six years of hands-on experience", "DE", "long shot"), ("Software Engineer", "Our team of 8 engineers has 10 years of experience", "DE", "good fit"),
    ("Senior Software Engineer", "You like good code", "DE", "gap"), ("(Senior) Software Engineer", "You like good code", "DE", "good fit"), ("Lead Software Engineer", "You like good code", "DE", "gap"),
    ("Staff Software Engineer", "You like good code", "DE", "long shot"), ("Member of Technical Staff", "You like good code", "DE", "good fit"), ("Software Engineer", "German is a plus", "DE", "good fit"),
    ("Software Engineer", "Fluent German required (C1)", "DE", "long shot"), ("Software Engineer", "Fluent in English or German", "DE", "good fit"),
    ("Software Engineer", "Sehr gute Deutschkenntnisse erforderlich", "DE", "long shot"), ("Software Engineer", "PhD in computer science required", "DE", "long shot"),
    ("Software Engineer", "Completed Master's degree in computer science", "DE", "gap"), ("Software Engineer", "Bachelor's or Master's degree required", "DE", "good fit"),
    ("Software Engineer", "We cannot offer visa sponsorship", "DE", "gap"), ("Software Engineer", "We cannot offer visa sponsorship", "IN", "good fit"),
    ("Software Engineer", "We offer visa sponsorship and relocation", "DE", "good fit"), ("Software Engineer", "Active security clearance needed", "DE", "long shot"),
    ("Software Engineer 2-4 years", "8+ years of experience", "IN", "good fit"), ("QA Automation Engineer", "You test our API", "DE", "unsure"), ("Quality Assurance Engineer", "You test our API", "DE", "unsure"), ("Teamlead Backend Engineering", "You like good code", "DE", "gap"), ("Kotlin Backend Engineer", "You like good code", "DE", "gap"),
    ("SDE-2", "You like good code", "IN", "good fit"), ("Senior/Staff Backend Engineer", "You like good code", "IN", "gap"), ("Sr. / Staff Backend Engineer", "You like good code", "IN", "gap"),
    ("Sr. Staff Backend Engineer", "You like good code", "IN", "long shot"), ("Staff/Principal Backend Engineer", "You like good code", "IN", "long shot")]
ADS += [("Software Engineer", line, "IN", want) for want, lines in {
    "unsure": ["3+ years of experience in software test automation", "2-3 years of hands-on experience with automated testing", "Minimum 3 years in QA", "3 years of professional experience as an SDET"],
    "good fit": ["Experience with test automation", "3+ years of experience in backend development, including testing", "Nice to have\n2+ years of experience in test automation", "3+ years of experience. You care about quality assurance",
                 "3+ years of experience in development and test automation"]}.items() for line in lines]
ADS += [("Software Engineer", line, "DE", want) for want, lines in {
    "good fit": ["We have a strong position in the German market", "Idealerweise sprichst du sowohl auf Englisch als auch auf Deutsch", "Unsere Website gibt es auf Englisch, das Team arbeitet auch in Pune", "Fluent English (German is a plus)", "Fluent German (nice to have)", "Business fluent German (optional)", "Fließend Deutsch (von Vorteil)", "German (A2) is required", "Strong team for our German-speaking customers", "Fluent English is required, German is preferred", "German is not mandatory",
                 "You don't need German, English is a must", "Good communication skills in English, German is a plus", "German A2 is required", "BS/MS/PhD in computer science required", "No PhD required",
                 "We offer free German classes", "You will work with our German and Indian teams", "1+ years of experience, 5+ years is a bonus", "Promotion cycles, minimum twice a year", "Scrum Master certificate required", "Over the past 10 years, we've been building great products", "Experience: 3-5 years",
                 "This job does not require a security clearance", "Nice to have\nFluent German\n5+ years of experience with Java\nA completed PhD\nWhat we offer\nGood coffee", "Bonus: 5+ years of experience",
                 "Advantageous\nYou have professional German skills.", "Bonus points if you have.\nA solid understanding of the German language", "It's a bonus if you have:\nFluent German",
                 "Fluent English: German and experience in B2B SaaS or two-sided marketplaces are a plus", "We teach in German and English classes", "Security: Leitung von Sicherheitsüberprüfungen der Architektur",
                 "After 14 years in construction tech, Lea and Jo are building a new company", "A paid sabbatical after every 8 years of working here", "5+ years is a useful guide, no rule", "A company with 10+ years in the market", "10-year exercise window for stock options",
                 "We sponsor visas for Germany; for any other country, you need to have an existing right to work", "Technology under U.S. export laws without sponsorship for an export license",
                 "Due to security clearance requirements, affiliations with countries listed by law may affect the process", "We help you to get a valid work permit", "Wohnsitz in Deutschland erforderlich",
                 "15+ years of innovation", "Bachelor's, Master's or PhD in computer science", "Master's degree or equivalent experience", "Master the full stack", "Scrum Master or agile coach",
                 "Master's degree in computer science, or already have relevant industry experience", "Ein starker Master- oder PhD-Abschluss in Informatik oder gleichwertige Erfahrung",
                 "What we don't require\nA PhD, or 8+ years on your CV. We care that you code well", "Useful, but not required\nA completed PhD", "Nice, but not required\nFluent German", "What's not required\nVery good German",
                 "Extra Awesome\nMaster's degree in computer science", "If you have a PhD or Masters degree this would be ideal, but we consider others too", "Between the scheduler and the EtherCAT master any change must pass a joint review",
                 "Our CTO holds a PhD in physics", "Work with PhD researchers from all over Europe", "Experience with master-slave replication", "5+ years of runway"],
    "gap": ["4+ years in software development", "5 or more years of experience", "5+ years in DevOps, SRE or cloud infrastructure", "Five or more years of relevant experience",
            "5-7 years as a data scientist", "five (5) years previous solutions engineering", "Typically 5+ years of experience, or equivalent experience as a founder", "Exp : 5+yrs", "5 to 7 years",
            "At least 5 years with Java", "Mindestens 5 Jahre Frontend-Entwicklung", "Running backends, typically 5+ years, with ownership", "5+ years of customer data platforms", "5-7 years of expericne in C",
            "Master's degree in computer science or mathematics", "Hold an MSc or PhD in robotics", "MS in Computer Science", "Dein Hintergrund: Master-Abschluss in Informatik", "This role does not\u00a0offer visa\u00a0sponsorship", "Visa sponsorship: Not available for this role",
            "You have a valid work permit to work in Germany", "We do not offer visa or relocation support at the moment", "Uneingeschränkte Arbeitserlaubnis in Deutschland", "Master's degree or PhD required", "Preferred qualifications:\nJava\nMinimum qualifications:\n5+ years of experience",
            "Ideally 8+ years of experience\nMinimum of 3 years of experience with Python", "Nice to have\n8+ years of experience", "We don’t offer visa sponsorship",
            "Visa sponsorship is not available for this role", "This role is not eligible for visa sponsorship"],
    "long shot": ["The ideal candidate speaks fluent German", "You are an excellent communicator in both English and German (additional languages are a big plus)", "PhD in computer vision, graphics, or a related field", "Du bringst sichere Deutschkenntnisse mit", "8 to 15 years", "Desired Candidate Profile\n8+ years of experience",
                  "Fluent in English and German. Other European languages are a plus", "Fluent German required, French is a plus", "Fluency in English plus good conversational German",
                  "You communicate clearly in English and German", "Du kommunizierst klar auf Deutsch und Englisch", "Du erklärst deine Arbeit sowohl auf Englisch als auch auf Deutsch", "Sie schreiben sowohl in Deutsch wie auch Englisch",
                  "Sie arbeiten sowohl in deutscher als auch in englischer Sprache", "Gute Deutsch- und Englischkenntnisse", "Deutsch auf Level B1 genügt",
                  "8+ years in SRE, DevOps, or cloud infrastructure", "7+ years shipping production ML systems", "seven or more years developing platforms", "Fluent German required\nWhat we offer: annual bonus", "You speak German fluently", "Muttersprache Deutsch", "Sprachen: Deutsch (mind. C1), Englisch",
                  "German at a professional level", "Mindestens 7 Jahre Berufserfahrung in der Softwareentwicklung", "You have professional German skills.", "A solid understanding of the German language", "Gute Deutschkenntnisse",
                  "You will be part of research; a PhD is required", "8+ years in software engineering", "eight (8) years of professional experience", "We're looking for someone with 6+ years of experience",
                  "Nice to have\nJava\nYour profile\n8+ years of experience", "Ideally you know Kafka.\nFluent German", "Nice to have\nFluent German required", "Preferred skills:\nAt least 8+ years of experience",
                  "Ideal candidate:\n8+ years of experience", "Nice to have\nJava\nExperience\n8+ years of experience", "Desire to learn\n8+ years of experience", "We cannot offer visa sponsorship. Active security clearance needed"]}.items() for line in lines]

ADS += [("Software Engineer", line, "AB", want) for want, lines in {
    "good fit": ["You like good code", "We sponsor visas", "Relocation support and visa help", "Proof of eligibility to work is needed", "Applicants must already be authorized to work in the country in which they apply", "No visa sponsorship in the US",
                 "French is a plus", "Knowledge of Polish or another language is an advantage", "The French market is our second largest", "Fluent English"],
    "gap": ["5+ years of experience"],
    "long shot": ["We cannot offer visa sponsorship", "You must have the right to work in the UK", "You need to be eligible to work in Ireland", "Fluent French required", "Fluent in English and Dutch", "Native or fluent Spanish speaker", "You speak Dutch",
                  "Fluent German required", "Active security clearance needed", "Nous construisons des logiciels pour les gens et nous aimons le bon travail. " * 30]}.items() for line in lines]


def rules():
    for *ask, want in PLACES:
        yield f"place {ask}", r.place(*ask), want
    for want, titles in TITLES.items():
        for t in titles.split(" ; "):
            yield f"title {t}", r.title_out(SOMEONE, t), want
    yield "SAP at SAP", r.title_out(P, "Software Engineer - SAP Business AI", "SAP"), None
    yield "German speaking, for a person with C1", r.title_out({**SOMEONE, "german": "c1"}, "Solutions Engineer (German Speaking)"), None
    yield "fewer years with a Master", r.years_asked("", "5+ years of experience, or 3 with a Master's degree", True), 3
    yield "months without the first year", len(r.months("Mar - Aug 2024")), 6
    page = "<p>Java</p><strong>Nice to have</strong><ul><li>Fluent German</li><li>8+ years</li></ul><h3>We offer</h3>"
    yield "headings in HTML", [x.strip() for x in r.musts(r.clean(page)).split("\n") if x.strip()], ["Java", "We offer"]
    yield "plain English is no skill", r.found(P, "We go out and make the rest of the net grow in spring. C level people express a spark."), (set(), set())
    for _, role, _ in r.applications(KIT):
        if role:
            yield "title of a past application", r.title_out(P, role) in (None, "student"), True
    yield "same job", len({r.same_job("DE", "X", t) for t in SAME}), 1
    yield "different jobs", len({r.same_job("DE", "X", t) for t in DIFFERENT}), len(DIFFERENT)
    pad = "We build software for people and care about good work. " * 12
    for title, line, where, want in ADS:
        yield f"ad {title} | {line} | {where}", r.judge(SOMEONE, title, f"{pad}\n{line}\nPython AWS Docker REST APIs React Kubernetes SQL", where)[0], want
    if not hasattr(r, "read_board"):                               # the readers are tested in test_all.py
        return
    ad = {"id": "1", "text": "Backend Engineer", "categories": {"location": "Berlin", "allLocations": [None]}, "lists": [{"text": None, "content": "x"}], "hostedUrl": "", "createdAt": 0}
    lever = [ad, {**ad, "text": None}, ad]

    def answer(system, url):                                       # a stand-in for the job sites: no network
        if url.endswith("/2"):
            raise OSError("404")
        return lever if system == "lv" else {"content": pad, "jobs": [{"id": i, "title": "Backend Engineer", "location": {"name": "Berlin"}, "absolute_url": ""} for i in (1, 2, 3)]}
    real, r.get = r.get, answer
    for system, new, error in ("lv", 3, ""), ("gh", 2, "x: OSError 404"):
        got = r.read_board(P, system, ("x", "X", "all", "DE"), "")
        yield f"one broken ad does not stop the board, {system}", (len(got[2]), got[3]), (new, error)
    r.get = real


def quick_judge():
    """gate() asks for the same ads again and again: remember the verdicts per profile."""
    real, memory, number = r.judge, {}, itertools.count()

    def judge(p, title, text, where, company=""):
        key = p.setdefault("number", next(number)), text
        if key not in memory:
            memory[key] = real(p, title, text, where, company)[:1]
        return memory[key]
    r.judge = judge


def accepted(kit, last):
    try:
        p = r.profile(r.read_kit(io.BytesIO(kit)) if isinstance(kit, bytes) else kit, last)
        r.gate(p, last, KIT["ads"])
        return p, ""
    except r.Held as why:
        return None, str(why)


def damaged():
    quick_judge()
    last = r.profile({**KIT, "content": {}})
    S, E, V, C = (KIT[n] for n in r.NEEDED + r.OPTIONAL)
    skills, dump = yaml.load(S, r.LOADER), lambda v: yaml.safe_dump(v, allow_unicode=True, sort_keys=False).encode()
    cut = lambda raw, share: raw[:raw.rfind(b"\n", 0, int(len(raw) * share)) + 1]

    def kit(folder="generic/", more=(), **new):
        files = {**dict(zip(r.NEEDED + r.OPTIONAL, (S, E, V, C))), **{k + ".yaml": v for k, v in new.items()}}
        box = io.BytesIO()
        with zipfile.ZipFile(box, "w", zipfile.ZIP_DEFLATED) as z:
            for name, raw in [*more, *((folder + n, v) for n, v in files.items() if v is not None), *((folder + n, v) for n, v in KIT["ads"].items())]:
                z.writestr(name, raw)
        return box.getvalue()

    def jobs(change):
        xp = yaml.load(E, r.LOADER)
        change(xp)
        return kit(experience_bank=dump(xp))

    iso = lambda s: re.sub(r"([A-Z][a-z]{2})[a-z]* (\d{4})", lambda m: f"{m[2]}-{list(r.MONTH).index(m[1].lower()) + 1:02}", str(s))
    page = b"<html><body>404 Not Found</body></html>"
    ok = {"today's kit": kit(), "skills cut at 98%": kit(skills_bank=cut(S, .98)), "skills under a new key": kit(skills_bank=dump({"skills": skills})),
          "20 new skills": kit(skills_bank=S + b"\n" + b"".join(b"Newtool%d:\n  aliases: [newtool%d]\n" % (i, i) for i in range(20))),
          "vague skill": kit(skills_bank=S + b"\nTeam:\n  aliases: [team]\n"), "odd entries": kit(skills_bank=S + b"\nNewA:\nNewB:\n  aliases: newb\n365:\n  aliases: [m365]\n"),
          "BOM": kit(skills_bank=b"\xef\xbb\xbf" + S), "UTF-16": kit(skills_bank=S.decode().encode("utf-16")), "Windows line ends": kit(skills_bank=S.replace(b"\n", b"\r\n")),
          "ISO dates": jobs(lambda x: [j.update(date=iso(j["date"])) for j in x["jobs"]]), "jobs as a table": jobs(lambda x: x.update(jobs={str(j["id"]): j for j in x["jobs"]})),
          "base part gone": jobs(lambda x: x.pop("base")), "vocab missing": kit(vocab=None), "vocab damaged": kit(vocab=V[:len(V) // 2 + 9] + b"\n\t: ["),
          "harmful pattern": kit(vocab=V.replace(b"tech:\n", b"tech:\n- term: evil\n  pattern: '(a+)+$'\n", 1)), "claims missing": kit(claims_policy=None),
          "unknown key and file": kit(vocab=V + b"\nnew_part:\n  a: 1\n", new_file=b"x: 1"), "folder renamed": kit("kit_v2/data/"), "files at the top": kit(""),
          "synonyms as a list": kit(vocab=dump({**yaml.load(V, r.LOADER), "synonyms": ["a"]})), "older copy in a subfolder": kit(more=[("generic/old/skills_bank.yaml", cut(S, .3))]), "impossible date": kit(vocab=V + b"\nupdated: 2026-02-30\n"),
          "base part gone, reduced kit": r.slim(r.read_kit(io.BytesIO(jobs(lambda x: x.pop("base")))))}
    held = {"skills cut at 60%": kit(skills_bank=cut(S, .6)), "skills cut at 90%": kit(skills_bank=cut(S, .9)), "skills cut in a line": kit(skills_bank=S[:len(S) // 2 + 7]),
            "skills empty": kit(skills_bank=b""), "skills = error page": kit(skills_bank=page), "skills missing": kit(skills_bank=None),
            "skills as a list": kit(skills_bank=dump([{"name": k} for k in skills])), "experience missing": kit(experience_bank=None),
            "jobs renamed": jobs(lambda x: x.update(positions=x.pop("jobs"))), "job dates gone": jobs(lambda x: [j.pop("date") for j in x["jobs"]]), "one job gone": jobs(lambda x: x["jobs"].pop()),
            "other employers": jobs(lambda x: [j.update(id=f"other{i}", title=f"Other {i}") for i, j in enumerate(x["jobs"])]), "claims emptied": kit(claims_policy=b"never_claim: {}\n"),
            "languages gone": jobs(lambda x: x["base"].pop("languages")), "vocab cut at 10%": kit(vocab=cut(V, .1)), "technology words renamed": kit(vocab=V.replace(b"tech:\n", b"terms:\n", 1)),
            "technology words = a number": kit(vocab=dump({**yaml.load(V, r.LOADER), "tech": 3.5})), "not a zip": page, "zip cut": kit()[:len(kit()) // 2], "zip damaged inside": kit()[:3000] + b"\0" * 500 + kit()[3500:], "empty file": b""}
    for name, raw, want in [*((n, v, True) for n, v in ok.items()), *((n, v, False) for n, v in held.items())][PART[0] - 1::PART[1]]:
        p, why = accepted(raw, last)
        yield f"kit: {name} {why}", p is not None, want


def slim():
    fields = "own proof since tech tools gap never jobs years german permit master applied n df names sent".split()
    small = r.slim(KIT)
    files, text = r.files(small), r.save(r.profile(small))
    with tempfile.TemporaryDirectory() as top:                     # written and read back like the folder kit/ in the repository
        for name, raw in files.items():
            path = pathlib.Path(top, name)
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(raw)
        again = r.profile(r.read_kit(top))
    last = r.load(text, part=True)
    broken = r.profile({**small, "vocab.yaml": None, "claims_policy.yaml": b"<html>", "ads": {}, "content": {}}, last)
    for field in fields:
        yield f"reduced kit: {field}", again[field] == P[field], True
        yield f"profile.json: {field}", last[field] == P[field], True
        yield f"optional files lost, last profile helps: {field}", broken[field] == P[field], True
    base = r.table(KIT["experience_bank.yaml"])["base"]
    secret = {w.lower() for v in (base.get("name"), base.get("github")) for w in re.findall(r"[\w-]{4,}", str(v or ""))} - {"github", "https"}
    secret |= {w.lower() for v in r.strings(base.get("contact")) for w in re.findall(r"[\w.+@-]{5,}", v) if re.search(r"[@\d]", w)}
    everything = (b"\n".join(files.values()).decode() + text).lower()
    yield "name, handle, phone or e-mail left", sum(w in everything for w in secret), 0      # never print the words themselves
    print(f"reduced kit: {len(files)} files, {sum(map(len, files.values())):,} bytes; profile.json: {len(text.encode()):,} bytes")


def replay():
    quick_judge()
    z, names = zipfile.ZipFile(sys.argv[1]), r.NEEDED + r.OPTIONAL
    steps = sorted((i.date_time, n, i.filename) for i in z.infolist() for f in [i.filename.rsplit("/", 1)[-1]] for n in names if f == n or f.startswith(n + ".bak"))
    begin, end = len(steps) * (PART[0] - 1) // PART[1], len(steps) * PART[0] // PART[1]
    kit, last = {"ads": KIT["ads"], "content": {}}, None
    for i, (day, name, file) in enumerate(steps[:end]):
        kit[name] = z.read(file)
        if i >= begin - 1 and all(n in kit for n in names):
            p, why = accepted(kit, last)
            last = p or last
            yield f"kit change {i} {day[:5]} {name}: {why}", bool(p), True


if __name__ == "__main__":
    results = [(what, got, want) for what, got, want in {"rules": rules, "damaged": damaged, "slim": slim, "replay": replay}[sys.argv[2]]()]
    wrong = [x for x in results if x[1] != x[2]]
    print(f"{' '.join(sys.argv[2:])}: {len(results)} checks, {len(wrong)} wrong", *(f"\n  {what}: got {got}, expected {want}" for what, got, want in wrong))
    sys.exit(bool(wrong))
