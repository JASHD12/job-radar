"""The kit: `send` locks a new version and puts it on the branch `kit`, `take` checks it and makes the profile."""
import hashlib, io, multiprocessing, pathlib, zipfile
from . import core
from .state import fetch, git, single_commit, stamp
from .vault import Locked, Vault

SECONDS = 120


def pack(kit):
    """Reduced kit -> bytes. The same kit always gives the same bytes."""
    box = io.BytesIO()
    with zipfile.ZipFile(box, "w", zipfile.ZIP_STORED) as z:
        for name, raw in sorted(core.files(core.slim(kit)).items()):
            z.writestr(zipfile.ZipInfo(name), raw)
    return box.getvalue()


def send(path):
    """-> message. Raises core.Held when the kit cannot be read; then nothing is sent."""
    try:
        raw = pack(core.read_kit(path))
        core.profile(core.read_kit(io.BytesIO(raw)))             # must be readable on the other side too
    except core.Held:
        raise
    except Exception as e:                                       # a kind of value that nobody expects
        raise core.Held(f"the kit cannot be read ({type(e).__name__})")
    if not fetch("state"):
        raise Locked("the repository is not set up yet: start the workflow once with mode setup")
    public = git("show", "refs/remotes/origin/state:radar.pub").decode()
    name = hashlib.sha256(public.encode() + raw).hexdigest()
    if fetch("kit") and git("show", "refs/remotes/origin/kit:kit.id").decode().strip() == name:
        return "no change"
    single_commit({"kit.enc": Vault.from_public(public).seal(raw), "kit.id": name.encode()}, "kit", "kit")
    return "sent"


def judge(raw, last, accept):
    """-> (text of the new profile, "") or (None, reason)"""
    try:
        kit = core.read_kit(io.BytesIO(raw))
        old = core.load(last, part=True) if last else None
        new = core.profile(kit, old)
        if not accept:
            core.gate(new, old, kit["ads"])
        return core.save(new), ""
    except core.Held as why:
        return None, str(why)
    except Exception as e:                                       # a kit that breaks the reader is held like any other bad kit
        return None, f"the check stopped with {type(e).__name__}"


def _child(pipe, *args):
    pipe.send(judge(*args))


def judge_apart(raw, last, accept=False, seconds=None, work=_child):
    """judge() in its own process: a kit that hangs or eats the memory cannot stop the search."""
    context = multiprocessing.get_context("fork")
    here, there = context.Pipe(duplex=False)
    child = context.Process(target=work, args=(there, raw, last, accept), daemon=True)
    child.start()
    there.close()
    try:
        return here.recv() if here.poll(seconds or SECONDS) else (None, "the check took too long")
    except EOFError:
        return None, "the check crashed"
    finally:
        child.kill()
        child.join()


def core_id():
    return hashlib.sha256(pathlib.Path(core.__file__).read_bytes()).hexdigest()[:16]


def take(st, status, accept=False):
    """Check a waiting kit. Changes `status` and the profile. -> "none" | "same" | "accepted" | "held" """
    if not fetch("kit"):
        return "none"
    name = git("show", "refs/remotes/origin/kit:kit.id").decode().strip()
    now = {"kit": name, "core": core_id()}
    done = {k: status.get(k) for k in now} == now
    if done and not (accept and status.get("held")):
        return "same"
    try:
        raw = st.vault.open(git("show", "refs/remotes/origin/kit:kit.enc"))
        text, why = judge_apart(raw, st.read("profile.enc"), accept)
    except Locked as e:
        text, why = None, str(e) + ". Send the kit again"
    if text:
        st.write("profile.enc", text)
        if status.get("used") != name:                           # new rules alone are no new kit
            status.update(used=name, since=stamp())
        status.update(now, held="")
        return "accepted"
    status.update(now, held=why)
    return "held"
