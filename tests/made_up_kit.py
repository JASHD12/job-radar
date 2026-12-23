"""A kit of a person who does not exist, for the tests. python3 tests/made_up_kit.py <folder> [linked]"""
import pathlib, random, sys
import yaml

JOB = """Python;Java;TypeScript;JavaScript;React;SQL;AWS;Docker;Kubernetes;PostgreSQL;Kafka;Terraform;REST APIs=rest api,rest;Git;Redis;FastAPI;LangChain;LLM=llms,large language model;
RAG=retrieval augmented generation;CI/CD=ci cd,continuous integration;Microservices=microservice;Node.js=node js,node;MongoDB;Airflow;Spark;pandas;PyTorch;Linux;GitHub Actions;Prometheus;Grafana""".replace("\n", "")
PROJECT = "Rust;C#;.NET;C++;Angular;Go=golang;dbt;Snowflake;Elasticsearch;GraphQL;MLflow;Azure;GCP=google cloud;Helm;RabbitMQ;Next.js;Oracle;React Native;scikit-learn;OpenAI API"
LISTED = "Django;Flask;Vue=vue js;NumPy;Jenkins;Ansible;Bash;Cassandra;DynamoDB;BigQuery;Databricks;Tableau;Power BI;Jira;Selenium;Playwright;Cypress;Jest;pytest;OpenTelemetry;Datadog;Nginx;gRPC;WebSockets;OAuth;Keycloak;Vault;ArgoCD;Istio;Celery"
MISSING = "Kotlin;Scala;PHP;Ruby;Swift;ABAP;Salesforce;Perl;COBOL;Haskell;Elixir;Clojure;Erlang;Solidity;MATLAB;Unity;Unreal;SharePoint;WordPress;Drupal".split(";")
THINGS = "billing;search;booking;logistics;payment;customer;sensor;order;fraud;invoice;stock;pricing;claims;travel;grocery;health;energy;fleet;media;music".split(";")
WORK = "dashboards;pipelines;forecasts;reports;alerts;imports;exports;audits;archives;schedules".split(";")


def rows(text):
    return [(n, a.split(",") if a else []) for n, _, a in (x.partition("=") for x in text.split(";"))]


def make(folder, linked=False):
    """linked: 40 applications name their ads, the other 20 ads are a sample of the market, and there are ready CVs"""
    top, rnd = pathlib.Path(folder), random.Random(7)
    (top / "content").mkdir(parents=True, exist_ok=True)
    job, project, listed = rows(JOB), rows(PROJECT), rows(LISTED) + [(f"{t.title()} {w}", []) for t in THINGS for w in WORK]
    write = lambda name, v: (top / name).write_text(yaml.safe_dump(v, allow_unicode=True, sort_keys=False), encoding="utf-8")
    write("skills_bank.yaml", {n: {"aliases": [n.lower()] + a, "note": "made up"} for n, a in job + project + listed})
    write("experience_bank.yaml", {
        "jobs": [{"id": "acorn", "title": "Software Engineer, Acorn Example GmbH", "date": "Jan 2023 - Dec 2024", "tools": [n for n, _ in job[:20]]},
                 {"id": "birch", "title": "Data Engineer, Birch Example Ltd", "date": "Mar 2021 - Dec 2022", "tools": [n for n, _ in job[15:]]},
                 {"id": "cedar", "title": "Developer, Cedar Example Inc", "date": "Jan 2020 - Feb 2021", "tools": ["Python", "SQL"], "internship": "Jan 2020 - Jun 2020"}],
        "projects": [{"id": "demo", "title": "Demo", "date": "2025", "tools": [n for n, _ in project]}],
        "base": {"name": "Robin Madeupname", "github": "https://github.com/robinmadeup0000", "contact": ["robin.madeup@example.com", "+49 000 0000000", "Visa holder (invented)"],
                 "languages": "English C1, German A2", "education": [{"date": "2015 - 2019", "title": "B.Sc. Computer Science"}]}})
    write("vocab.yaml", {"tech": [n for n, _ in job + project + rows(LISTED)] + MISSING + [f"Exampletool{i}" for i in range(20)], "synonyms": {"kubernetes": ["k8s"], "postgresql": ["postgres"]}})
    write("claims_policy.yaml", {"never_claim": {n: "never used" for n in MISSING[:12]}})
    names = [n for n, _ in job + project]
    for i in range(60):
        some = rnd.sample(names, 12)
        some += ["Jenkins"] if linked and i >= 40 else []
        text = [f"Backend Engineer {i}", "We build software for people who care about good work and we would like to do it together with you. " * 5, "Your profile"]
        (top / f"jobs_example_{i}.txt").write_text("\n".join(text + [f"- Experience with {', '.join(some)}", "- 2+ years of professional experience"]), encoding="utf-8")
    for i, role in enumerate(["Backend Engineer", "Data Engineer (m/w/d)", "Machine Learning Engineer", "Working Student Software Engineering"] * (10 if linked else 1)):
        write(f"content/example_{i}.yaml", {"meta": {"company": f"Example {i} GmbH", "role": role, **({"ad": f"jobs_example_{i}.txt"} if linked else {})}})
    if linked:
        write("content/template.yaml", {"meta": {"template": True, "company": "Nobody"}})
        for market in ("germany_fulltime", "india", "global"):
            for key, role in (("swe", "Software Engineer"), ("ai", "AI Engineer"), ("qa", "QA Automation Engineer")):
                write(f"content/robin_madeupname_{key}_{market}.yaml", {"meta": {"generic": True, "company": "Any", "market": market, "role_cv": key, "role": role}})
    return top


if __name__ == "__main__":
    make(sys.argv[1], "linked" in sys.argv[2:])
