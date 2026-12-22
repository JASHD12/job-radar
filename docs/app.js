"use strict";
// Opens the encrypted list. The password and the opened list never leave this browser.
// Text from job ads is only ever inserted with textContent, never as HTML.
const $ = id => document.getElementById(id);
const owner = location.hostname.split(".")[0], repo = location.pathname.split("/")[1];
const DATA = `https://raw.githubusercontent.com/${owner}/${repo}/state/`;
const ACTIONS = `https://github.com/${owner}/${repo}/actions/workflows/scan.yml`;
const PLACES = {DE: "Germany", IN: "India", EU: "Remote Europe"};
const VERDICTS = {"good fit": "Good fit", gap: "Small gap", unsure: "Unsure"};
const STEP = 50;
let key = null, list = null, limit = STEP, timer = 0;
const picked = {where: new Set(), verdict: new Set(), mark: "open"};

// ---- storage of this browser: marks per job, and the key when "Remember" is on ----
const store = {
  get(name, other) { try { return JSON.parse(localStorage.getItem(`job-radar.${name}`)) ?? other; } catch { return other; } },
  set(name, value) { try { localStorage.setItem(`job-radar.${name}`, JSON.stringify(value)); } catch { /* private window */ } },
};
let marks = store.get("marks", {});
const lastVisit = store.get("visit", "");

function keyStore(mode, work) {
  return new Promise((done, fail) => {
    const open = indexedDB.open("job-radar", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("keys");
    open.onerror = () => fail(open.error);
    open.onsuccess = () => {
      const db = open.result, ask = work(db.transaction("keys", mode).objectStore("keys"));
      ask.onsuccess = () => { done(ask.result); db.close(); };
      ask.onerror = () => { fail(ask.error); db.close(); };
    };
  });
}
const savedKey = () => keyStore("readonly", s => s.get("page")).catch(() => null);
const saveKey = k => keyStore("readwrite", s => s.put(k, "page")).catch(() => {});
const forgetKey = () => keyStore("readwrite", s => s.delete("page")).catch(() => {});

// ---- lock: the same steps as in radar/vault.py ----
async function makeKey(password) {
  const raw = await crypto.subtle.importKey("raw", new TextEncoder().encode(password.trim()), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({name: "PBKDF2", hash: "SHA-256", salt: new TextEncoder().encode("job-radar/page/v1"), iterations: 600000},
    raw, {name: "AES-GCM", length: 256}, false, ["decrypt"]);
}

class NotThere extends Error {}
class WrongKey extends Error {}

async function load(name) {
  const answer = await fetch(DATA + name, {credentials: "omit", cache: "no-cache"});
  if (answer.status === 404) throw new NotThere();
  if (!answer.ok) throw new Error(`GitHub answered ${answer.status}`);
  return answer.arrayBuffer();
}

async function open(name) {
  const data = await load(name);
  let plain;
  try {
    plain = await crypto.subtle.decrypt({name: "AES-GCM", iv: data.slice(0, 12)}, key, data.slice(12));
  } catch { throw new WrongKey(); }
  const size = new DataView(plain).getUint32(0);
  return new Response(new Blob([plain.slice(4, 4 + size)]).stream().pipeThrough(new DecompressionStream("deflate"))).text();
}

// ---- small helpers ----
function el(tag, text, cls) {
  const e = document.createElement(tag);
  if (text) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}
function button(text, work, pressed) {
  const b = el("button", text);
  b.type = "button";
  if (pressed !== undefined) b.setAttribute("aria-pressed", String(pressed));
  b.addEventListener("click", () => work(b));
  return b;
}
function labelled(name, text, cls) {
  const p = el("p", "", cls);
  p.append(el("span", `${name}: `, "label"), text);
  return p;
}
const day = s => s ? new Date(s).toLocaleDateString("en-GB", {day: "numeric", month: "short"}) : "";
function ago(s) {
  const m = Math.max(0, Math.round((Date.now() - new Date(s)) / 60000));
  return m < 60 ? `${m} min ago` : m < 2880 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`;
}
function download(name, text) {
  const a = el("a");
  a.href = URL.createObjectURL(new Blob([text], {type: "text/plain"}));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

// ---- list ----
const isNew = j => lastVisit !== "" && j.first > lastVisit;
const VIEWS = {
  open: ["To do", j => !marks[j.key]], fresh: ["New", j => !marks[j.key] && isNew(j)],
  applied: ["Applied", j => marks[j.key] === "applied"], hidden: ["Hidden", j => marks[j.key] === "hidden"],
};

function mark(job, value) {
  marks = store.get("marks", {});                                // another tab may have changed them
  if (marks[job.key] === value) delete marks[job.key]; else marks[job.key] = value;
  store.set("marks", marks);
  draw();
}

function card(job) {
  const li = el("li"), box = el("div"), h = el("h2", job.title);
  li.append(el("div", String(job.score), `score ${job.verdict.split(" ")[0]}`), box);
  li.firstChild.title = "Score out of 100";
  if (isNew(job)) h.append(el("span", "New", "new"));
  box.append(h, el("p", `${job.company}, ${job.city}${job.where === "EU" ? " (remote in Europe)" : ""}`));
  box.append(el("p", [VERDICTS[job.verdict], job.date ? `posted ${day(job.date)}` : `found ${day(job.first)}`].join(", "), "meta"));
  if (job.ai) box.append(labelled(`AI check, ${job.ai.fit} match`, job.ai.summary));
  if (job.skills.length) box.append(labelled("Your skills", job.skills.join(", ")));
  const gaps = [...job.gaps, ...(job.ai ? job.ai.gaps : [])];
  if (gaps.length) box.append(labelled("Gaps", gaps.join(", "), "gaps"));
  if (job.notes.length) box.append(labelled("Good to know", job.notes.join(", ")));
  const actions = el("div", "", "actions");
  if (/^https:\/\//.test(job.url)) {
    const a = el("a", "Apply", "main");
    a.href = job.url; a.target = "_blank"; a.rel = "noopener noreferrer";
    actions.append(a);
  }
  actions.append(
    button(marks[job.key] === "applied" ? "Applied" : "Mark as applied", () => mark(job, "applied"), marks[job.key] === "applied"),
    button(marks[job.key] === "hidden" ? "Hidden" : "Hide", () => mark(job, "hidden"), marks[job.key] === "hidden"),
    button("Ad text", () => showAd(job)),
    button("Copy kit command", async b => {
      try { await navigator.clipboard.writeText(job.command); b.textContent = "Copied"; } catch { b.textContent = "Not possible"; }
      setTimeout(() => { b.textContent = "Copy kit command"; }, 2000);
    }));
  box.append(actions);
  return li;
}

async function showAd(job) {
  $("ad-title").textContent = `${job.title}, ${job.company}`;
  $("ad-text").textContent = "Loading…";
  $("ad-save").hidden = true;
  $("ad").showModal();
  try {
    const text = await open(job.text);
    $("ad-text").textContent = text;
    $("ad-save").hidden = false;
    $("ad-save").onclick = () => download(job.file, text);
  } catch (e) {
    $("ad-text").textContent = e instanceof NotThere ? "The text of this ad is not stored. Please open the job with Apply." : "The text could not be loaded. Please try again.";
  }
}

function chips() {
  for (const [id, names] of [["where", PLACES], ["verdict", VERDICTS]]) {
    $(id).replaceChildren(...Object.entries(names).map(([v, name]) => button(name, () => {
      if (!picked[id].delete(v)) picked[id].add(v);
      limit = STEP; draw();
    }, picked[id].has(v))));
  }
  $("mark").replaceChildren(...Object.entries(VIEWS).map(([v, [name, test]]) =>
    button(`${name} ${list.jobs.filter(test).length}`, () => { picked.mark = v; limit = STEP; draw(); }, picked.mark === v)));
}

function draw() {
  const focus = document.activeElement?.closest(".chips"), at = focus ? [...focus.children].indexOf(document.activeElement) : -1;
  chips();
  if (at >= 0) focus.children[at]?.focus();
  const words = $("search").value.toLowerCase().split(/\s+/).filter(Boolean);
  const hits = list.jobs.filter(j => VIEWS[picked.mark][1](j) && (!picked.where.size || picked.where.has(j.where)) && (!picked.verdict.size || picked.verdict.has(j.verdict))
    && words.every(w => [j.title, j.company, j.city, ...j.skills].join(" ").toLowerCase().includes(w)));
  $("count").textContent = hits.length ? `${hits.length} ${hits.length === 1 ? "job" : "jobs"}, best first`
    : list.jobs.length ? "No job matches these filters." : "No jobs yet. They appear here after the first search.";
  $("jobs").replaceChildren(...hits.slice(0, limit).map(card));
  $("more").hidden = hits.length <= limit;
  $("held").hidden = !list.held;
  if (list.held) {
    const a = el("a", "Run the workflow with mode accept-kit");
    a.href = ACTIONS; a.target = "_blank"; a.rel = "noopener noreferrer";
    $("held").replaceChildren(`Your newest kit was not used, the search goes on with the last good one. Reason: ${list.held}. Fix the kit and send it again. If it is right as it is: `, a, ".");
  }
  for (const id of ["dropped", "boards"]) {
    $(id).hidden = !list[id].length;
    $(id).querySelector("ul").replaceChildren(...list[id].map(x => el("li", x)));
  }
}

async function status() {
  let text = list.kit ? `Kit from ${day(list.kit)}` : "No kit yet";
  try {
    const run = JSON.parse(new TextDecoder().decode(await load("run.json")));
    if (run.last) text = `Last search ${ago(run.last)}. ${text}`;
  } catch { /* before the first search */ }
  if (key) $("status").textContent = text;
}

async function refresh() {
  const text = await open("list.page");
  if (!key) return;                                              // locked in the meantime
  const now = JSON.parse(text);
  if (JSON.stringify(now) !== JSON.stringify(list)) { list = now; draw(); }
  await status();
}

async function enter(k, remember) {
  key = k;
  await refresh();
  if (remember) { store.set("remember", true); await saveKey(k); }
  store.set("visit", new Date().toISOString().replace(/\.\d+Z$/, "Z"));
  $("gate").hidden = true; $("app").hidden = false; $("lock").hidden = false;
  $("password").value = "";
  clearInterval(timer);
  timer = setInterval(() => { if (!document.hidden) refresh().catch(() => {}); }, 5 * 60000);
}

function lock() {
  key = list = null;
  clearInterval(timer);
  $("jobs").replaceChildren(); $("held").replaceChildren(); $("count").textContent = $("status").textContent = $("ad-text").textContent = $("ad-title").textContent = "";
  for (const id of ["dropped", "boards"]) $(id).querySelector("ul").replaceChildren();
  $("search").value = "";
  $("gate").hidden = false; $("app").hidden = true; $("lock").hidden = true;
}

function explain(e) {
  return e instanceof WrongKey ? "This password does not open the list." : e instanceof NotThere ? "GitHub does not show the list yet. If the set-up has just finished, try again in five minutes. Otherwise run the workflow once with mode setup."
    : "The list could not be loaded. Check your connection and try again.";
}

$("unlock").addEventListener("submit", async event => {
  event.preventDefault();
  $("problem").textContent = "Opening…";
  try {
    await enter(await makeKey($("password").value), $("remember").checked);
    $("problem").textContent = "";
  } catch (e) { lock(); $("problem").textContent = explain(e); }
});
$("lock").addEventListener("click", async () => { store.set("remember", false); lock(); await forgetKey(); $("password").focus(); });
$("search").addEventListener("input", () => { limit = STEP; draw(); });
$("more").addEventListener("click", () => { limit += STEP; draw(); });
$("ad-close").addEventListener("click", () => $("ad").close());

savedKey().then(async k => {
  if (!k) return;
  if (!store.get("remember", false)) return forgetKey();         // Lock counts at once, also when the page was closed before the key was gone
  try { await enter(k, false); } catch (e) {
    lock();
    if (e instanceof WrongKey) await forgetKey();
    $("problem").textContent = explain(e);
  }
});
