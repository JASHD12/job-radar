"""Runs `radar` with a made-up world instead of the internet: python3 tests/fake.py <world.json> scan"""
import datetime, json, os, pathlib, sys, urllib.error
from radar import mail, run, sources, state

world = json.loads(pathlib.Path(sys.argv[1]).read_text())
box = pathlib.Path(world["mailbox"])


def call(system, url, etag=None, raw=False):                     # raw: only robots.txt, and this world has none
    if url not in world["web"]:
        raise urllib.error.HTTPError(url, 404, "", {}, None)
    data = world["web"][url]
    if isinstance(data, int):
        raise urllib.error.HTTPError(url, data, "", {}, None)
    tag = str(hash(json.dumps(data, sort_keys=True)))
    return (None, etag) if etag == tag else (data, tag)


class Server:
    def __enter__(self):
        if world.get("mail") == "down":
            raise OSError("no")
        if world.get("mail") == "killed":
            os._exit(9)
        return self

    def __exit__(self, *_):
        return False

    def login(self, *_):
        pass

    def send_message(self, m):
        n = len(list(box.iterdir()))
        (box / f"{n:03}.json").write_text(json.dumps({"id": m["Message-ID"], "subject": m["Subject"], "to": m["To"], "text": m.get_body().get_content(), "files": [a.get_filename() for a in m.iter_attachments()]}))


class Claude:
    """Answers like the AI: says about every ad what the world tells it."""
    calls = read = wrote = 0
    messages = property(lambda self: self)

    def parse(self, **k):
        from types import SimpleNamespace
        from radar.ai import Answer, Reason
        Claude.calls += 1
        with open(box.parent / "asked.txt", "a") as f:
            f.write(k["messages"][0]["content"].partition("<ad>\n")[2].partition("\n")[0] + "\n")
        if world["ai"] == "none":
            raise TypeError
        return SimpleNamespace(stop_reason="end_turn", parsed_output=Answer(fit=world["ai"], summary="Made-up answer.", reasons=[Reason(skill="Python", quote="Experience with Python")], gaps=[]))


sources.call, mail.connect = call, lambda *_: Server()
state.now = lambda: datetime.datetime.fromisoformat(world["now"])
if world.get("ai"):
    run.claude = Claude
os.environ["PYTHONHASHSEED"] = "0"
sys.argv = ["radar"] + sys.argv[2:]
import radar.__main__
