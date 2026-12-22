"""Memory of the program: the branch `state`. Private files end with .enc or .page (for the website) and are encrypted, the others hold only public technical data."""
import datetime, json, pathlib, subprocess, time
from .vault import Locked, Vault


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def stamp(t=None):
    return (t or now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def age(text):
    """Hours since a stamp. No stamp = a very long time ago."""
    if not text:
        return 1e9
    then = datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    return (now() - then).total_seconds() / 3600


class GitError(Exception):
    pass


def git(*args, cwd=".", data=None, tries=1):
    """Run git. Its error text is never shown, because it can hold names."""
    for n in range(tries):
        r = subprocess.run(["git", *args], cwd=cwd, input=data, capture_output=True)
        if r.returncode == 0:
            return r.stdout
        if n + 1 < tries:
            time.sleep(2 ** (n + 1))
    raise GitError(f"git {args[0]} failed with code {r.returncode}")


def fetch(branch):
    """-> commit of a branch on origin, or None when the branch does not exist."""
    if not git("ls-remote", "--heads", "origin", f"refs/heads/{branch}", tries=4).strip():
        return None
    git("fetch", "-q", "--depth=1", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}", tries=4)
    return git("rev-parse", f"refs/remotes/origin/{branch}").decode().strip()


def single_commit(files, message, branch):
    """Replace a branch by one commit that holds exactly these files."""
    rows = [f"100644 blob {git('hash-object', '-w', '--stdin', data=raw).decode().strip()}\t{name}" for name, raw in files.items()]
    tree = git("mktree", data=("\n".join(rows) + "\n").encode()).decode().strip()
    commit = git(*IDENTITY, "commit-tree", tree, "-m", message).decode().strip()
    git("push", "-q", "--force", "origin", f"{commit}:refs/heads/{branch}", tries=4)


IDENTITY = ("-c", "user.name=job-radar", "-c", "user.email=job-radar@localhost.invalid", "-c", "commit.gpgsign=false")


class State:
    def __init__(self, vault, root="state"):
        self.vault, self.root, self.was = vault, pathlib.Path(root), {}

    @classmethod
    def load(cls, vault, root="state"):
        if not fetch("state"):
            raise Locked("no branch state: start the workflow once with mode setup")
        s = cls(vault, root)
        if s.root.exists():
            git("worktree", "remove", "--force", str(s.root))
        git("worktree", "prune")
        git("worktree", "add", "-q", "--detach", str(s.root), "refs/remotes/origin/state")
        if (s.root / "radar.pub").read_text() != vault.public_text():
            raise Locked("RADAR_KEY does not belong to this memory: use the old password or start mode setup")
        return s

    # -- files. A name that ends with .enc or .page is encrypted. Only changed content is written, because every encryption gives new bytes.
    def read(self, name, default=None):
        path = self.root / name
        raw = path.read_bytes() if path.exists() else None
        if raw is not None and name.endswith(".enc"):
            raw = self.vault.open(raw)
        elif raw is not None and name.endswith(".page"):
            raw = self.vault.page_open(raw)
        self.was[name] = raw
        return default if raw is None else raw.decode()

    def write(self, name, text, block=2048):
        raw = text.encode("utf-8", "replace")
        if name not in self.was:
            self.read(name)
        if self.was[name] != raw:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.vault.seal(raw) if name.endswith(".enc") else self.vault.page_seal(raw, block) if name.endswith(".page") else raw)
            self.was[name] = raw

    def read_json(self, name, default):
        text = self.read(name)
        return default if text is None else json.loads(text)

    def write_json(self, name, value):
        self.write(name, json.dumps(value, ensure_ascii=False, indent=0, sort_keys=True))

    def names(self, folder):
        return sorted(f"{folder}/{p.name}" for p in (self.root / folder).glob("*")) if (self.root / folder).exists() else []

    def delete(self, name):
        (self.root / name).unlink(missing_ok=True)
        self.was.pop(name, None)

    # -- jobs already seen: public ids only
    def seen(self, system, board):
        text = self.read(f"seen/{system}/{board}.tsv", "")
        return {r[0]: [r[1], r[2]] for r in (x.split("\t") for x in text.splitlines()) if len(r) == 3}

    def save_seen(self, system, board, seen):
        self.write(f"seen/{system}/{board}.tsv", "".join(f"{i}\t{first}\t{gone}\n" for i, (first, gone) in sorted(seen.items())))

    # -- ad texts
    def text_name(self, key):
        return f"texts/{self.vault.code(key)}.page"

    def push(self, message="run"):
        git("add", "-A", cwd=self.root)
        if git("status", "--porcelain", cwd=self.root).strip():
            git(*IDENTITY, "commit", "-q", "-m", message, cwd=self.root)
            commit = git("rev-parse", "HEAD", cwd=self.root).decode().strip()
            git("push", "-q", "origin", f"{commit}:refs/heads/state", tries=4)     # from the main checkout: the login of GitHub's machine belongs to it

    def squash(self):
        """Forget the history, keep the files."""
        self.push()
        commit = git(*IDENTITY, "commit-tree", "HEAD^{tree}", "-m", "weekly clean-up", cwd=self.root).decode().strip()
        git("push", "-q", "--force", "origin", f"{commit}:refs/heads/state", tries=4)
        git("reset", "-q", "--soft", commit, cwd=self.root)


def setup(vault):
    """Create the branch state. A memory that was locked with another password is replaced."""
    from . import page
    start = {"radar.pub": vault.public_text().encode(), page.NAME: vault.page_seal(page.empty().encode(), page.BLOCK)}     # the empty list lets the user test the password
    if fetch("state"):
        old = git("show", "refs/remotes/origin/state:radar.pub").decode()
        if old == vault.public_text():
            return "memory is there already"
        single_commit(start, "new memory", "state")
        return "new password: the memory starts new, send the kit again"
    single_commit(start, "new memory", "state")
    return "memory created"
