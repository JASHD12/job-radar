"""One run: check the kit, read the boards that are due, judge new jobs, save, mail. The website shows what was saved."""
import collections, concurrent.futures, datetime, hashlib, json, os, signal, threading, time, zoneinfo
import yaml
from . import core, health, kit, letter, mail, page, sites, sources, state
from .match import title_words
from .state import State, age, stamp
from .vault import Vault

RANK = {"good fit": 3, "gap": 2, "unsure": 2, "long shot": 1}
ORDER = {"good fit": 0, "gap": 1, "unsure": 2}


class TooSlow(Exception):
    pass


def _bell(*_):
    raise TooSlow


def judge(p, title, text, where, company, seconds=5):
    """core.judge() with a time limit: a single strange ad must never stop every run. Main thread only."""
    before = signal.signal(signal.SIGALRM, _bell)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        return core.judge(p, title, text, where, company)
    except Exception:                                            # also TooSlow
        return "unsure", 0, ["odd text"], set(), set()
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def plain(company):
    return core.re.sub(r"\W+|\b(?:gmbh|ag|se|inc|ltd|limited)\b", "", company.lower())


class Meter:
    """Stands between ai.ask() and the Claude client and counts tokens."""
    def __init__(self, client):
        self.client, self.messages, self.calls, self.read, self.wrote, self.lock = client, self, 0, 0, 0, threading.Lock()

    def parse(self, **k):
        with self.lock:
            self.calls += 1
        r = self.client.messages.parse(**k)
        with self.lock:
            self.read += r.usage.input_tokens
            self.wrote += r.usage.output_tokens
        return r


def claude():
    if not (os.environ.get("ANTHROPIC_API_KEY") or "").strip():
        return None
    import anthropic
    return Meter(anthropic.Anthropic(timeout=40, max_retries=1))


class Run:
    def __init__(self, st, cfg, boards):
        self.st, self.cfg, self.list, self.begin = st, cfg, {f"{b.system}/{b.token}": b for b in boards}, time.time()
        self.status, self.run = st.read_json("status.enc", {}), st.read_json("run.json", {})
        self.boards, self.items = st.read_json("boards.json", {}), st.read_json("alerts.enc", {})
        self.jobs, self.client, self.fresh, self.trouble = {}, claude(), [], []
        for name in st.names("jobs"):
            self.jobs.update({k: r for k, r in st.read_json(name, {}).items() if r["w"] in letter.PLACE})        # a newer program may have stored other places: going back to this one stays possible
        self.load_profile()

    def load_profile(self):
        text = self.st.read("profile.enc")
        self.p, self.pid = (core.load(text), hashlib.sha256((text + kit.core_id()).encode()).hexdigest()[:12]) if text else (None, "")
        self.applied = collections.defaultdict(list)
        for company, role in self.p["applied"] if self.p else []:
            self.applied[plain(company)].append(role)
        self.ads = [set(x) for x in (self.p or {}).get("ads", [])]
        self.sent = [(plain(c), set(titles), n) for c, titles, n in (self.p or {}).get("sent", [])]

    def applied_to(self, rec):
        return ", ".join(sorted({r for r in self.applied.get(plain(rec["c"]), []) if r})[:3]) or ("yes" if plain(rec["c"]) in self.applied else "")

    def done(self, rec, text):
        """Did the owner apply to this job? The same company with nearly the text of the saved ad or with the same long title, or nearly the same text under another company name."""
        now, title = core.pieces(text), core.same_job("", "", rec["t"])[2]
        like = [len(now & ad) / min(len(now), len(ad)) if min(len(now), len(ad)) >= 5 else 0 for ad in self.ads]
        long = sum(" " not in w for w in title_words(rec["t"])) >= 5                                       # "Software Engineer" is no proof: one company has many jobs with that name
        for company, titles, n in self.sent:                     # n: number of the saved ad, None = the kit does not say which one
            if company == plain(rec["c"]) and (long and title in titles or (max(like, default=0) if n is None else like[n]) > 0.65) or n is not None and like[n] > 0.85 and len(now) >= 20:
                return True
        return False

    # ---- save ----
    def save(self):
        keep = self.cfg["keep_days"]
        for k in [k for k, r in self.jobs.items() if age(r["first"]) > 24 * keep["jobs"]]:
            del self.jobs[k]
        for k in [k for k, i in self.items.items() if age(i["at"]) > 24 * keep["alerts"]]:
            del self.items[k]
        parts = collections.defaultdict(dict)                    # up to 256 small files by board: a search changes about ten of them
        for k, r in self.jobs.items():
            parts[self.st.vault.code("part " + k.rpartition("/")[0])[:2]][k] = r
        for part, recs in parts.items():
            self.st.write(f"jobs/{part}.page", json.dumps(recs, ensure_ascii=False, indent=0, sort_keys=True), 4096)
        for name in self.st.names("jobs"):
            if name[5:-5] not in parts:                          # also removes the old files, one per day
                self.st.delete(name)
        alive = {self.st.text_name(k) for k, r in self.jobs.items() if r.get("v") and age(r["first"]) <= 24 * keep["texts"]}
        waiting = {self.st.text_name(k) for k, i in self.items.items() if i["state"] == "pending" and k in self.jobs}
        rows = page.shown(self)
        on_page = {self.st.text_name(k) for k, _ in rows}
        for name in self.st.names("texts"):
            if name not in alive | waiting | on_page:
                self.st.delete(name)
        for name, value in (("status.enc", self.status), ("run.json", self.run), ("boards.json", self.boards), ("alerts.enc", self.items)):
            self.st.write_json(name, value)
        self.st.write(page.NAME, page.text(self, [line_of(r, 0) for r in self.dropped()], self.problems(), rows), page.BLOCK)
        self.st.write(page.MORE, page.more(self, rows), page.BLOCK)
        if age(self.run.get("companies") or "2000-01-01T00:00:00Z") > 3 or not all((self.st.root / name).exists() for name in page.FAR.values()):           # two large files that nobody needs to the minute
            self.run["companies"] = stamp()
            best = []
            for area, name in page.FAR.items():
                far = page.shown(self, area)
                few = page.few(far)
                best += few
                self.st.write(name, page.abroad(self, few, len(far)), page.BLOCK)
            self.st.write(page.FIRMS, page.companies(self, rows + best, sites.ours().values()), page.BLOCK)
        self.st.push()

    # ---- for lists and page ----
    def dropped(self):
        """Ten jobs of the last week that the title rules dropped: the same ten all day."""
        day = stamp()[:10]
        out = [k for k, r in self.jobs.items() if r.get("out") in ("title", "other technology", "spoken language") and self.since(7) <= r["first"][:10] < day]
        return [self.jobs[k] for k in sorted(out, key=lambda k: self.st.vault.code(day + k))[:10]]

    def problems(self):
        bad = [f"{n}: error {b.get('error')} since {b['trouble'][:10]}" + (", may have moved" if b.get("error") == "404" else "")
               for n, b in self.boards.items() if n in self.list and b.get("trouble") and age(b["trouble"]) > 24]
        return bad + [f"{n}: {b['fell']}, may have moved" for n, b in self.boards.items() if n in self.list and b.get("fell", "") >= self.since(2)]

    # ---- kit ----
    def note(self, name, subject, text):
        self.items[name] = {"to": "note", "state": "pending", "at": stamp(), "subject": subject, "text": text}

    def take_kit(self, accept=False):
        before = self.status.get("held")
        try:
            result = kit.take(self.st, self.status, accept)
        except Exception as e:                                   # the kit can never stop the search
            print("kit check not possible:", type(e).__name__)
            return "none"
        if result == "accepted":
            self.load_profile()
        if result == "held" and self.status["held"] != before:
            self.note("note/kit", "Kit needs attention", f"Your newest kit was not used, the search goes on with the last good one.\n\nReason: {self.status['held']}\n\n"
                      "Fix the kit and send it again. If the kit is right as it is: GitHub, Actions, scan, Run workflow, mode accept-kit.")
        if result != "none":
            health.alarm("Kit needs attention", bool(self.status.get("held")))
        print("kit:", result)
        return result

    # ---- judge ----
    def record(self, rec, text):
        """Fill verdict and score of a job. -> True when it stands higher than ever before."""
        v, points, why, own, gap = judge(self.p, rec["t"], text, rec["w"], rec["c"])
        said = core.found({"own": self.p["names"], "gap": self.p["gap"]}, text)[0]                          # what the ad itself names, not the kit's word for it
        skill = lambda s: self.p["own"].get(core.words(s), s)
        weight = lambda s: -core.math.log((self.p["n"] + 1) / (self.p["df"][skill(s)] + 0.5)) * self.p["proof"].get(skill(s), 0)
        rec.update(v=v, score=points, why=why, said=len(said or own), visa=core.visa(text, rec["w"] == "WW") if rec["w"] in core.FAR else "", own=sorted(said or own, key=lambda s: (weight(s), s))[:8], has=sorted(own), miss=sorted(gap), german=core.in_german(text), applied=self.done(rec, text), kit=self.pid, out=None)
        return self.rise(rec)

    def rise(self, rec):
        rank, best = RANK[rec["v"]], rec.get("best", 0)
        rec["best"] = max(rank, best)
        if best < 2 <= rank:
            rec["risen"] = stamp()                               # from now on the page shows it, perhaps only because of a new kit
        if rank > best:
            rec.pop("ai", None)
        return rank > best and rec["w"] not in core.FAR                  # abroad: no mails and no AI calls

    def judge_again(self):
        """A new kit or new rules: judge all jobs with a stored text again, newest first."""
        stop = time.time() + self.cfg["seconds"]["judge_again"]
        old = [k for k, r in self.jobs.items() if r["kit"] != self.pid and age(r["first"]) <= 24 * self.cfg["keep_days"]["texts"] and not r.get("gone")]
        for k in sorted(old, key=lambda k: (self.jobs[k]["w"] not in core.FAR, self.jobs[k]["first"]), reverse=True):
            if time.time() > stop:
                break
            r = self.jobs[k]
            if r.get("out"):
                if not core.title_out(self.p, r["t"], r["c"]):
                    name = f"{r['s']}/{r['b']}"                    # its text was never stored: read the board again
                    self.status.setdefault("again", {}).setdefault(name, []).append(r["id"])
                    if name in self.boards:
                        self.boards[name]["next"] = ""
                r["kit"] = self.pid
            elif why := core.title_out(self.p, r["t"], r["c"]):
                r.update(out=why, kit=self.pid)
            else:
                text = self.st.read(self.st.text_name(k))
                if text is None:
                    r["kit"] = self.pid
                elif self.record(r, text.partition("\n")[2]) and not self.settled(k):
                    self.fresh.append(k)

    def settled(self, k):
        return self.items.get(k, {}).get("to") == "mail" and self.items[k]["state"] == "sent"

    # ---- boards ----
    def read(self, names, since="", stop=float("inf"), dry=False):
        """Read boards, all systems side by side. -> readings in the order they arrive"""
        def one(name):
            if time.time() > stop:
                return name, None
            b, again = self.boards.get(name, {}), self.status.get("again", {}).get(name, ())
            full = dry or age(b.get("full")) > self.cfg["full_hours"].get(name[:2], 24) or b.get("reader") != sites.READER.get(name[:2], sites.READER[""])        # from time to time all pages: only then closed jobs are noticed
            return name, (full, sources.read_board(self.p, self.list[name], {} if full else b.get("etags", {}), known[name], since, again, stop))
        known = {n: set() if dry else set(self.forget(n) or self.st.seen(*n.split("/", 1))) for n in names}
        groups = collections.defaultdict(list)
        for n in names:
            groups[sources.sites.line(*n.split("/", 1))].append(n)
        pools = [concurrent.futures.ThreadPoolExecutor({"ef": 1, "wd": 1, "fh": 2, "sm": 16}.get(system[:2], 8)) for system in groups]        # Eightfold and Workday are slow: one list after the other, or none gets to its end
        try:
            for f in concurrent.futures.as_completed([pool.submit(one, n) for pool, g in zip(pools, groups.values()) for n in g]):
                if f.result()[1] and f.result()[1][1].state != "cut":          # cut: it counts as not reached and comes first in the next search
                    yield f.result()
        finally:
            for pool in pools:
                pool.shutdown(cancel_futures=True)

    def forget(self, name):
        """Company sites: which pages are not for us is remembered, so new places need one new look at them. Only once, or the search never gets to the end."""
        b = self.boards.get(name, {})
        if name[:2] == "sm" and b.get("read") and b.get("reader") != sites.READER[""]:
            seen = self.st.seen(*name.split("/", 1))
            self.st.save_seen(*name.split("/", 1), {i: s for i, s in seen.items() if f"{name}/{i}" in self.jobs})
            b.update(reader=sites.READER[""], full="")

    def make(self, j, spot, title, firm):
        where = letter.abroad(j.where, core.world if spot == "WW" else core.abroad) if spot in core.FAR else j.where
        return {"s": j.system, "b": j.board, "id": j.id, "t": title, "c": firm, "w": spot, "where": where[:120], "d": j.date, "u": j.url[:400], "first": stamp(), "kit": self.pid}

    def absorb(self, name, full, r, first=False):
        """Take one reading into the memory."""
        b, t = self.boards.setdefault(name, {}), stamp()
        if r.state == "error":
            b.update(bad=b.get("bad", 0) + 1, error=r.error, next="")
            b.setdefault("trouble", t)
            pause = sources.paused.get(name[:2], "") if name[:2] in sources.ONE_HOST else "3600"
            if r.error == "429" and pause.isdigit():
                b["next"] = stamp(state.now() + datetime.timedelta(seconds=min(int(pause), 6 * 3600)))
            if r.error == "403" and b["bad"] >= 3:
                b["next"] = stamp(state.now() + datetime.timedelta(hours=24))
            return
        if r.state == "unchanged":                               # the same answer again confirms jobs that were missing in the last one
            seen = self.st.seen(*name.split("/", 1))
            for i, s in seen.items():
                if s[1] == "1":
                    s[1] = t[:10]
                    if f"{name}/{i}" in self.jobs:
                        self.jobs[f"{name}/{i}"]["gone"] = s[1]
            self.st.save_seen(*name.split("/", 1), seen)
        if r.state == "ok":
            seen, today = self.st.seen(*name.split("/", 1)), t[:10]
            for i in r.outside + r.old:
                seen.setdefault(i, [today, ""])
            tries = self.status.setdefault("tries", {})
            rows, was_open = list(r.new), self.status.setdefault("open", {})
            if first and r.late:
                was_open[name] = sorted(r.late)                  # their text comes later, but they are no news
            for i, (j, spot, title, firm) in r.failed.items():
                tries[f"{name}/{i}"] = tries.get(f"{name}/{i}", 0) + 1
                if tries[f"{name}/{i}"] >= 3:                    # otherwise one broken ad makes the program read this board again and again
                    r.late.discard(i)
                    if spot:
                        rows.append((j, spot, title, firm, None, None))
                    else:
                        seen[i] = [today, ""]
            for j, spot, title, firm, why, text in rows:
                k = f"{name}/{j.id}"
                rec = self.jobs.get(k) or self.make(j, spot, title, firm)
                rec.update(out=why, kit=self.pid, **({"open": True} if first or j.id in was_open.get(name, ()) else {}))
                if why:
                    rec.setdefault("best", 0)
                elif text is None:
                    rec.update(v="unsure", score=0, why=["no text"], own=[])
                    if self.rise(rec):
                        self.fresh.append(k)
                else:
                    self.st.write(self.st.text_name(k), f"{title}\n{text}")
                    if self.record(rec, text):
                        self.fresh.append(k)
                self.jobs[k] = rec
                seen[j.id] = [seen.get(j.id, [today])[0], ""]
                tries.pop(k, None)
                self.run["new_job"] = t
            for i in r.ids & set(seen):                          # open again
                seen[i][1] = ""
                rec = self.jobs.get(f"{name}/{i}", {})
                if not rec.get("dead"):                          # the company itself said that this one is closed
                    rec.pop("gone", None)
            for i, (ref, last) in r.facts.items():
                if f"{name}/{i}" in self.jobs:
                    self.jobs[f"{name}/{i}"].update(ref=ref, seen=last)
            if r.complete:
                for i, s in seen.items():                        # closed = missing in two complete readings
                    s[1] = "" if i in r.ids else today if s[1] == "1" else s[1] or "1"
                    if len(s[1]) == 10 and f"{name}/{i}" in self.jobs:
                        self.jobs[f"{name}/{i}"]["gone"] = s[1]
            limit = str((state.now() - datetime.timedelta(days=self.cfg["keep_days"]["ids_of_closed_jobs"])).date())
            half_year = str((state.now() - datetime.timedelta(days=sources.INDEXES.get(name[:2], 180))).date())
            seen = {i: s for i, s in seen.items() if not (len(s[1]) == 10 and s[1] < limit or i not in r.ids and s[0] < half_year)}
            self.st.save_seen(*name.split("/", 1), seen)
            if r.complete and b.get("jobs", 0) >= 10 and len(r.ids) < 0.3 * b["jobs"]:
                b["fell"] = f"{t[:10]}: from {b['jobs']} to {len(r.ids)} jobs"
            if r.complete:
                b["jobs"] = len(r.ids)
            if not r.late:
                was_open.pop(name, None)
            again = self.status.get("again", {})
            again[name] = [i for i in again.get(name, []) if i in r.late]
            if not again[name]:
                del again[name]
        for k in ("trouble", "error"):
            b.pop(k, None)
        late = bool(r.late)                                      # keep no new ETag: the next answer would be "not changed" and the job lost
        paged, refused = name[:2] in sources.sites.PAGES, r.refused and name[:2] in sources.sites.PAGES
        at_once = late and not (paged and (refused or len(r.late) < 10))       # all pages again, only for a few texts or right after a refusal: that can wait
        wait = max(self.cfg["due_minutes"][name[:2]], 60 if refused else 0)
        b.update(bad=0, read=b.get("read") or t, next="" if at_once else stamp(state.now() + datetime.timedelta(minutes=wait)))
        if r.state == "ok":
            unsure = paged and r.complete and any(s[1] == "1" for s in seen.values())       # the next reading must be complete too
            b["etags"] = {} if late or unsure else r.etags
            if full and not late and (r.complete or name[:2] != "fh"):           # a list cut by the time limit is read in full again, or closed jobs would stay
                b["full"] = t
                b["reader"] = sites.READER.get(name[:2], sites.READER[""])

    def confirm(self, names):
        """Lists of many companies still show jobs that are closed. Ask the companies: jobs on the page first, each one once a day.
        Only the boards that were just read: their part of the memory is saved anyway."""
        most, stop = self.cfg["links"]["per_search"], time.time() + self.cfg["links"]["seconds"]
        keys = [k for k, r in self.jobs.items() if k.rpartition("/")[0] in names and r.get("ref") and r.get("v") in ORDER and not r.get("out") and not r.get("gone")
                and age(r["first"]) <= 24 * self.cfg["page"]["days"] and age(r.get("asked")) > 24]
        if not keys:
            return
        top = {k for k, _ in page.shown(self)}
        keys = sorted(keys, key=lambda k: (k not in top, self.jobs[k]["w"] in core.FAR, -self.jobs[k]["score"], k))[:most]
        lines, lists = collections.defaultdict(list), {}
        for k in keys:                                           # one after the other at the same host, or in Ashby's case at the same company
            lines[self.jobs[k]["ref"].partition(":")[0]].append(k)

        def one(mine):
            return [(k, sources.still_open(self.jobs[k]["ref"], lists)) for k in mine if time.time() < stop]
        count = collections.Counter()
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            for k, answer in (x for got in pool.map(one, lines.values()) for x in got):
                rec, count[answer] = self.jobs[k], count[answer] + 1
                rec["asked"] = stamp()
                if answer:
                    rec["checked"] = stamp()[:10]
                elif answer is False:
                    rec["gone"] = rec["dead"] = stamp()[:10]
        print("links:", sum(count.values()), "checked,", count[False], "closed,", count[None], "without an answer")

    def due(self):
        """Boards to read now, the longest overdue first. Five minutes early is fine: starts never come exactly 15 minutes apart."""
        known = [n for n in self.list if self.boards.get(n, {}).get("read")]
        soon = stamp(state.now() + datetime.timedelta(minutes=5))
        ready = sorted((n for n in known if self.boards[n].get("next", "") <= soon), key=lambda n: self.boards[n].get("next", ""))
        return ready, [n for n in self.list if n not in known and self.boards.get(n, {}).get("next", "") <= soon]

    def since(self, days):
        return str((state.now() - datetime.timedelta(days=days)).date())

    # ---- decide ----
    def group(self, rec):
        return "|".join(core.same_job(rec["w"], rec["c"], rec["t"]))

    def collect(self, keys, risen=()):
        """One entry per job, also when it is open in several cities. -> keys that need a decision"""
        alerted, out = {}, []
        for k, i in self.items.items():
            if i["to"] != "note" and i["state"] != "left" and age(i["at"]) <= 24 * self.cfg["mail"]["same_job_again_days"]:
                alerted.setdefault(i["group"], k)
        for k in dict.fromkeys(keys):
            rec = self.jobs[k]
            if rec.get("out") or rec["v"] == "long shot" or rec.get("gone"):
                continue
            g = self.group(rec)
            other = alerted.get(g)
            if other and other != k and k not in risen:
                if other in self.jobs and letter.city(rec) not in self.jobs[other].get("also", []) + [letter.city(self.jobs[other])]:
                    self.jobs[other].setdefault("also", []).append(letter.city(rec))
                continue
            alerted[g] = k
            out.append(k)
        return out

    def ask(self, keys, seconds, most=None, per_day=None):
        """AI check, several at a time. A job without an answer simply gets none, an old answer stays until the new one is there.
        A job that is open in several cities needs one answer. After a failure the next try comes 15 minutes later, then the wait doubles, up to a day."""
        if not self.client:
            return
        from . import ai
        day, n = self.status.get("ai_day") or ["", 0]
        n = n if day == stamp()[:10] else 0
        valid = lambda r: r.get("ai") and r.get("ai_of") == ai.basis(self.p, r)
        answered, wanted = {self.group(r): r for r in self.jobs.values() if valid(r) and not r.get("gone")}, {}
        for k in keys:
            rec, tries = self.jobs[k], self.jobs[k].get("ai_no") or [0, ""]
            if not valid(rec) and (other := answered.get(self.group(rec))):
                rec.update(ai=other["ai"], ai_of=ai.basis(self.p, rec))
            elif not valid(rec) and (not tries[0] or age(tries[1]) >= min(24, 0.2 * 2 ** (tries[0] - 1))):
                wanted.setdefault(self.group(rec), k)
        room = max(0, (per_day or self.cfg["ai"]["calls_per_day"]) - n)
        keys, stop = list(wanted.values())[:room if most is None else min(room, most)], time.time() + seconds
        texts = {k: self.st.read(self.st.text_name(k)) for k in keys}

        def one(k):
            if time.time() > stop or not texts[k]:
                return None
            try:
                return ai.ask(self.client, self.cfg["ai"]["model"], self.p, self.jobs[k]["t"], texts[k].partition("\n")[2])
            except Exception as e:
                print("AI check not possible:", type(e).__name__)
        silent = heard = 0
        with concurrent.futures.ThreadPoolExecutor(self.cfg["ai"]["parallel"]) as pool:
            for k, answer in zip(keys, pool.map(one, keys)):
                rec = self.jobs[k]
                if answer:
                    rec.update(ai=answer, ai_of=ai.basis(self.p, rec))
                    rec.pop("ai_no", None)
                    self.status["ai_good"] = stamp()
                elif texts[k]:
                    rec["ai_no"] = [(rec.get("ai_no") or [0])[0] + 1, stamp()]
                heard, silent = heard + (answer is not None), silent + (answer is None and bool(texts[k]))
        if heard:
            self.status.pop("ai_bad", None)
        elif silent:
            self.status.setdefault("ai_bad", stamp())
        month = self.status.setdefault("ai_use", {}).setdefault(stamp()[:7], [0, 0, 0])
        month[:] = [month[0] + self.client.calls, month[1] + self.client.read, month[2] + self.client.wrote]
        self.status["ai_day"] = [stamp()[:10], n + self.client.calls]
        self.client.calls = self.client.read = self.client.wrote = 0

    def decide(self, k):
        rec, n = self.jobs[k], self.items.get(k, {}).get("n", 0)
        fit = (rec.get("ai") or {}).get("fit")
        if rec["v"] == "good fit":
            to = "daily" if fit == "weak" else "mail"
        else:
            to = "mail" if fit == "strong" else "ask" if fit is None and self.client and rec["why"] != ["no text"] and n < 2 else "daily"
        if to == "mail" and (rec.get("open") or rec["d"] and rec["d"] < self.since(self.cfg["mail"]["max_age_days"])):
            to = "daily"
        self.items[k] = {"to": to, "state": "pending", "at": stamp(), "group": self.group(rec), "n": n + (to == "ask")}

    # ---- mail ----
    def deliver(self):
        """Send what waits. Everything is already saved as pending, so a crash here loses nothing."""
        if not mail.ready():
            for i in self.items.values():                        # the page shows them already: mail that is switched on later must not repeat them
                if i["state"] == "pending" and i["to"] != "ask":
                    i["state"] = "sent"
            return
        out, singles = [], []
        for k, i in self.items.items():
            if i["state"] == "pending" and i["to"] == "note":
                out.append((self.st.vault.code(k + i["at"]), i["subject"], i["text"], {}))
            elif i["state"] == "pending" and i["to"] == "mail":
                singles.append(k)
        singles = [k for k in singles if k in self.jobs]
        singles.sort(key=lambda k: (ORDER[self.jobs[k]["v"]], -self.jobs[k]["score"]))
        names = {self.st.vault.code(k + i["at"]): [k] for k, i in self.items.items()}
        if len(singles) > self.cfg["mail"]["single_per_run"]:
            recs, code = singles[:40], self.st.vault.code("|".join(sorted(singles[:40])))
            names[code] = recs
            out.append((code, f"{len(recs)} new jobs", letter.many([self.jobs[k] for k in recs], self.applied_to), {}))
        else:
            for k in singles:
                out.append((self.st.vault.code(k + self.items[k]["at"]), *letter.single(self.jobs[k], self.applied_to(self.jobs[k]), self.st.read(self.st.text_name(k)))))
        sent = mail.send(out)
        for code in sent:
            for k in names[code]:
                self.items[k]["state"] = "sent"
        if out:
            health.alarm("E-mail is failing", len(sent) < len(out))

    def send_now(self, name, subject, text):
        ok = bool(mail.ready() and mail.send([(self.st.vault.code(name), subject, text, {})]))
        if mail.ready():
            health.alarm("E-mail is failing", not ok)
        return ok

    def daily(self):
        m, here = self.cfg["mail"], state.now().astimezone(zoneinfo.ZoneInfo(self.cfg["mail"]["timezone"]))
        day = str(here.date())
        if not mail.ready():
            if self.run.get("daily") != day:
                self.run.update(daily=day, daily_at=stamp())
            return
        if here.strftime("%H:%M") < m["daily_time"] or self.run.get("daily") == day:
            return
        ready, low = [], 0
        for k, i in self.items.items():
            if i["to"] == "daily" and i["state"] == "pending":
                rec = self.jobs.get(k)
                if not rec or rec.get("gone"):
                    i["state"] = "left"
                elif rec["score"] < m["daily_min_score"] and rec["why"] != ["no text"]:
                    i["state"], low = "left", low + 1
                else:
                    ready.append(k)
        ready.sort(key=lambda k: -self.jobs[k]["score"])
        show, rest = ready[:m["daily_max_jobs"]], ready[m["daily_max_jobs"]:]
        last = self.run.get("daily_at") or self.since(1) + "T00:00:00Z"
        new = [r for r in self.jobs.values() if r["first"] > last and not r.get("open") and r["w"] not in core.FAR]
        count = collections.Counter("dropped by title" if r.get("out") else r["v"] for r in new)
        bad = self.problems()
        use = self.status.get("ai_use", {}).get(stamp()[:7], [0, 0, 0])
        foot = [f"New since the last list: {len(new)} jobs. {count['long shot']} long shots, {count['dropped by title']} dropped by title, {low} below score {m['daily_min_score']}, {len(rest)} wait for the next list.",
                f"Kit: {'HELD: ' + self.status['held'] if self.status.get('held') else 'in use'}, last accepted {(self.status.get('since') or 'never')[:10]}.",
                f"AI check this month: {use[0]} calls, about ${use[1] * 1e-7 + use[2] * 5e-7:.2f}." if self.client else "AI check: no key."]
        foot += ["No AI answer for more than 24 hours."] if self.client and use[0] and age(self.status.get("ai_good")) > 24 else []
        foot += ["Boards with problems: " + " · ".join(bad[:20])] if bad else []
        text = (letter.many([self.jobs[k] for k in show], self.applied_to) or "No new jobs for this list.") + "\n\n--\n" + "\n".join(foot) + "\n"
        if self.send_now(f"daily {day}", f"Daily list {day}: {len(show)} jobs", text):
            for k in show:
                self.items[k]["state"] = "sent"
            for k in rest:
                if age(self.items[k]["at"]) > 24 * m["daily_wait_days"]:
                    self.items[k]["state"] = "left"
            self.run.update(daily=day, daily_at=stamp())

    def weekly(self):
        here = state.now().astimezone(zoneinfo.ZoneInfo(self.cfg["mail"]["timezone"]))
        week = "-".join(map(str, here.isocalendar()[:2]))
        if here.weekday() != self.cfg["mail"]["weekly_day"] or here.strftime("%H:%M") < self.cfg["mail"]["daily_time"] or self.run.get("weekly") == week:
            return False
        text = "Ten jobs the title rules dropped last week. If one of them was right for you, tell the agent that looks after Job Radar.\n\n"
        text += "\n".join(f"- {line_of(r)} ({r['out']})" for r in self.dropped()) + "\n"
        if mail.ready() and not self.send_now(f"weekly {week}", "Weekly check: dropped jobs", text):
            return False
        self.run["weekly"] = week
        health.keep_timer()
        return True


def line_of(r, link=1):
    return f"{mail.line(r['t'], 90)} · {mail.line(r['c'], 40)} · {letter.PLACE[r['w']]}" + (f" · {letter.link(r)}" if link else "")


# ---- modes ----
def normal(run, accept=False):
    event, last = os.environ.get("GITHUB_EVENT_NAME", ""), run.run.get("last")
    health.start_timer()
    if event == "schedule":
        if age(last) < 40 / 60:
            print("backup timer: the last search is young enough")
            return
        run.run["gaps"] = run.run.get("gaps", 0) + 1
        if run.run["gaps"] > 1:
            health.alarm("Timer does not run", True)
    elif event == "workflow_dispatch" and not accept and 0.15 < age(last) < 0.4:           # the regular timer is back
        for old in ("timer", "gaps"):
            run.run.pop(old, None)
        health.alarm("Timer does not run", False)
    run.take_kit(accept)
    if run.p and run.run.get("first_done"):
        run.judge_again()
        ready, new = run.due()
        stop, risen, counts = run.begin + 30 + run.cfg["seconds"]["boards"], set(run.fresh), collections.Counter()
        share = time.time() + (stop - time.time()) * (0.5 if new else 1)             # a few large sites can fill every search: boards that joined later get half of the time
        for name, (full, r) in run.read(ready, stop=share):
            run.absorb(name, full, r)
            counts[r.state] += 1
        late = []
        if new and time.time() < stop:                           # a board that joined the list later: only its ten best go into the daily list
            before = set(run.fresh)
            for name, (full, r) in run.read(new, run.since(run.cfg["first"]["days"]), stop):
                run.absorb(name, full, r, first=True)
                counts[r.state] += 1
                mine = sorted((k for k in run.fresh if k not in before and k.startswith(name + "/")), key=lambda k: (-RANK[run.jobs[k]["v"]], -run.jobs[k]["score"]))
                late += mine[:10]
            run.fresh = [k for k in run.fresh if k in before] + late
        run.confirm({name for name in ready if name[:2] == "fh" and (run.boards[name].get("next") or "") > stamp()})
        waiting = [k for k, i in run.items.items() if i["to"] == "ask" and i["state"] == "pending" and k in run.jobs]
        keys = list(dict.fromkeys(run.collect(run.fresh, risen) + waiting))
        run.ask(keys, run.cfg["seconds"]["ai"])
        for k in keys:
            run.decide(k)
        run.ask([k for k, r in page.shown(run) if not r["applied"]], run.cfg["seconds"]["ai"], run.cfg["ai"]["page_per_search"], run.cfg["ai"]["page_per_day"])
        still = [(k, r) for k, r in run.jobs.items() if not r.get("gone") and page.listed(run, r)]                                 # numbers of open ads, no word about matches
        print("open:", dict(sorted(collections.Counter(r["w"] for _, r in still).items())), "from lists of many companies:", sum(k[:2] in sources.INDEXES for k, _ in still),
              "in doubt:", sum(page.last_sign(r)[1] for _, r in still), "test portals:", sum(bool(sites.TEST_PORTAL.search(r.get("ref", "").partition("|")[2].partition("/")[0])) for _, r in still))
        print("boards:", dict(counts), "not reached:", len(ready) + len(new) - sum(counts.values()), "paused:", sorted(sources.paused))
        weekday = state.now().weekday() in (1, 2, 3, 4)
        if weekday or age(run.run.get("new_job")) < 48:
            health.alarm("No new jobs", age(run.run.get("new_job")) > 48)
    else:
        print("no search yet:", "start mode first" if run.p else "no accepted kit")
    run.run["last"] = stamp()
    run.save()
    run.deliver()
    if run.run.get("first_done"):
        run.daily()
        run.weekly()
        if run.run.get("tidy") != stamp()[:10]:                  # old versions of the memory are of no use
            run.run["tidy"] = stamp()[:10]
            run.save()
            run.st.squash()
    run.save()
    health.alarm("Job search is failing", False)


def first(run):
    """First reading of all boards: every open job is noted, the best of the last 30 days come as one ranked list."""
    if run.run.get("first_done"):
        print("the first reading is done already")
        return
    run.take_kit()
    if not run.p:
        raise SystemExit("no accepted kit yet: send the kit first")
    sources.SPACING["gh"] = 0.3
    counts = collections.Counter()
    for name, (full, r) in run.read(run.due()[1], run.since(run.cfg["first"]["days"])):
        run.absorb(name, full, r, first=True)
        counts[r.state] += 1
    keys = run.collect([k for k, r in run.jobs.items() if r.get("v") and r["w"] not in core.FAR])
    keys.sort(key=lambda k: (ORDER[run.jobs[k]["v"]], -run.jobs[k]["score"]))
    run.ask(keys[:run.cfg["first"]["ai"]], 180)
    better = {"strong": 0, None: 1, "possible": 1, "weak": 3}
    keys.sort(key=lambda k: (better[(run.jobs[k].get("ai") or {}).get("fit")], ORDER[run.jobs[k]["v"]], -run.jobs[k]["score"]))
    best = keys[:run.cfg["first"]["list"]]
    for k in keys:
        run.items[k] = {"to": "daily", "state": "sent" if k in best else "left", "at": stamp(), "group": run.group(run.jobs[k]), "n": 0}
    run.note("note/first", f"First list: the {len(best)} best open jobs", "These jobs were already open. From now on you get only new ones.\n\n" + letter.many([run.jobs[k] for k in best], run.applied_to))
    run.run.update(first_done=stamp(), last=stamp(), new_job=stamp(), daily_at=stamp())
    print("boards:", dict(counts))
    run.save()
    run.deliver()
    run.save()


def dry_run(run):
    """Read everything, change nothing. The result goes to the mailbox, on your own computer (RADAR_SHOW=1) to the screen."""
    if not run.p:
        raise SystemExit("no accepted kit yet: send the kit first")
    counts, open_jobs, groups, dropped, new = collections.Counter(), collections.Counter(), {}, collections.Counter(), 0
    since = run.since(8)
    for name, (_, r) in run.read(list(run.list), since, dry=True):
        counts[r.state] += 1
        open_jobs[name[:2]] += len(r.ids)
        for j, spot, title, firm, why, text in r.new:
            if spot in core.FAR:                                 # jobs abroad stand only on the website
                continue
            new += 1
            if why:
                dropped[why] += 1
                continue
            rec = run.make(j, spot, title, firm)
            run.record(rec, text)
            groups.setdefault(run.group(rec), rec)
    print("boards:", dict(counts), "open jobs:", dict(open_jobs))
    verdicts = collections.Counter(r["v"] for r in groups.values())
    text = f"New jobs of the last 8 days: {new}. Dropped: {dict(dropped)}. Different jobs: {len(groups)}, {dict(verdicts)}.\n\n"
    best = sorted((r for r in groups.values() if r["v"] in ORDER), key=lambda r: (ORDER[r["v"]], -r["score"]))
    text += "\n".join(f"{r['v']:8} {r['score']:3} {line_of(r)} {'; '.join(r['why'])}" for r in best) + "\n"
    if os.environ.get("RADAR_SHOW") == "1":
        print(text)
    elif not run.send_now("dry " + stamp(), "Dry run", text):
        print("no mail: set the mail secrets to see the result")


def doctor(st, boards):
    """Does every address answer from here? The result is public: only names, numbers and titles that everybody can see."""
    just_read = {n for n, b in st.read_json("boards.json", {}).items() if b.get("next", "") > stamp() and not b.get("trouble")}

    def one(b):
        try:
            # one robots.txt for hundreds of companies: worth a look every time, also when the last search read them
            closed = b.system in sources.OPEN and not all(map(sources.sites.allowed, sources.addresses(b.system, b.token)))
            if f"{b.system}/{b.token}" in just_read and not closed:                # not twice in 15 minutes
                return f"{b.system}\t{b.token}\tok\t\tthe last search read it"
            jobs, _, _ = sources.listing(b, {}, _All())          # asks no address that robots.txt refuses
            if b.system in {**sources.sites.FILES, **sources.sites.PAGES} and jobs:
                near = [j for j in jobs if core.place(j.where, j.country, b.home)]
                looks.append(f"{sources.sites.look(b, (near or jobs)[0])} | {len(near)} of {len(jobs)} near")
            return f"{b.system}\t{b.token}\tok\t{len(jobs)}\t" + " | ".join(mail.line(j.title, 60).replace("\t", " ") for j in jobs[:3])
        except Exception as e:
            return f"{b.system}\t{b.token}\t{type(e).__name__} {getattr(e, 'code', '')}\t0\t"
    sources.strict = sources.sites.allowed
    for system in sources.OPEN:                                  # before all boards start, or eight of them would ask for the same file at once
        try:
            sources.sites.allowed(sources.addresses(system, "x")[0])
        except Exception:                                        # every board will show the error
            pass
    groups, looks = collections.defaultdict(list), []
    for b in boards:
        groups[b.system].append(b)
    pools = [concurrent.futures.ThreadPoolExecutor(8) for _ in groups]
    rows = [f.result() for f in [pool.submit(one, b) for pool, g in zip(pools, groups.values()) for b in g]]
    st.write("doctor.tsv", "\n".join(rows) + "\n")
    st.push("doctor")
    good = sum("\tok\t" in r for r in rows)
    print(f"doctor: {good} of {len(rows)} boards answer")
    print("\n".join(" ".join(r.split("\t")[:3]) for r in rows if "\tok\t" not in r))
    print("\n".join(sorted(looks)))


class _All:
    """Every id is known: read only the first page."""
    def __contains__(self, _):
        return True


def ai_test(run):
    """Asks the AI about the 40 best jobs of the page. The answers come by mail, or on the page when no mail is set up."""
    if not run.client:
        raise SystemExit("ANTHROPIC_API_KEY is missing")
    keys = [k for k, _ in page.shown(run) if run.st.read(run.st.text_name(k))][:40]
    groups = {run.group(run.jobs[k]) for k in keys}
    for r in run.jobs.values():
        if run.group(r) in groups:
            for x in ("ai", "ai_no"):
                r.pop(x, None)
    run.ask(keys, 240)
    answers = sum(bool(run.jobs[k].get("ai")) for k in keys)
    run.send_now("ai " + stamp(), f"AI test: {answers} of {len(keys)} answered", letter.many([run.jobs[k] for k in keys], run.applied_to))
    if not mail.ready():
        run.save()                                               # the page shows the answers
    print("AI test:", "answers came" if answers else "no answer")
    if keys and not answers:
        raise SystemExit("no answer from Claude: check the key and its credit")


def main(mode="normal", root="state"):
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and not os.environ.get("RADAR_KEY") and not state.fetch("state"):
        print("not set up yet")                                  # a new repository: no alarm
        return
    vault = Vault.from_password(os.environ.get("RADAR_KEY"))
    if mode == "setup":
        print(state.setup(vault))
        ok = mail.ready() and mail.send([(vault.code("test " + stamp()), "Job Radar: test mail", "The mail settings work. Next step: send the kit.\n", {})])
        print("test mail:", "sent" if ok else "not sent" if mail.ready() else "mail secrets missing")
        return
    with open("config.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    boards = sources.companies("data/companies.txt")
    st = State.load(vault, root)
    if mode == "doctor":
        return doctor(st, boards)
    run = Run(st, cfg, boards)
    {"normal": normal, "accept-kit": lambda r: normal(r, True), "first": first, "dry-run": dry_run, "ai-test": ai_test}[mode](run)
