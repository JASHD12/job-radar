"""Alarms as GitHub issues. Everybody can read them: only neutral titles, never a detail."""
import json, os, urllib.request

LABEL = "health"
TEXT = {
    "Job search is failing": "The next good run closes this.",
    "Kit needs attention": "The search goes on with the last good kit. The reason is in your e-mail.",
    "E-mail is failing": "Check the mail secrets of this repository. Nothing is lost: waiting mails go out when it works again.",
    "Timer stopped": "The 15-minute timer did not start the search. The backup timer runs every two hours.",
    "No new jobs": "No new job of any kind in 24 hours. Perhaps the job sites refuse this program."}


def api(method, path, body=None):
    ask = urllib.request.Request(f"{os.environ.get('GITHUB_API_URL', 'https://api.github.com')}/repos/{os.environ['GITHUB_REPOSITORY']}{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(ask, timeout=20) as r:
        raw = r.read()
        return json.loads(raw) if raw else None


def alarm(title, on):
    """Open the issue when there is trouble, close it when it is over. Never stops a run."""
    if not (os.environ.get("GH_TOKEN") and os.environ.get("GITHUB_REPOSITORY")):
        return
    try:
        mine = [i for i in api("GET", f"/issues?labels={LABEL}&state=open&per_page=100") if i["title"] == title and "pull_request" not in i]
        if on and not mine:
            owner = os.environ["GITHUB_REPOSITORY"].split("/")[0]
            api("POST", "/issues", {"title": title, "labels": [LABEL], "body": f"{TEXT[title]} @{owner}"})
        for i in [] if on else mine:
            api("PATCH", f"/issues/{i['number']}", {"state": "closed"})
    except Exception as e:
        print("alarm not possible:", type(e).__name__)


def keep_timer():
    """GitHub switches off timers of public repositories after 60 quiet days."""
    try:
        api("PUT", "/actions/workflows/scan.yml/enable")
    except Exception as e:
        print("timer not renewed:", type(e).__name__)
