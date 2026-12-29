"use strict";
// Opens the encrypted list. The password and the opened list never leave this browser.
// Text from job ads is only ever inserted with textContent, never as HTML.
const $ = id => document.getElementById(id);
const owner = location.hostname.split(".")[0], repo = location.pathname.split("/")[1];
const DATA = `https://raw.githubusercontent.com/${owner}/${repo}/state/`;
const ACTIONS = `https://github.com/${owner}/${repo}/actions/workflows/scan.yml`;
const PLACES = {DE: "Germany", IN: "India", EU: "Remote Europe", AB: "Rest of Europe, Dubai", WW: "Worldwide with visa"};
const FAR = {AB: "abroad.page", WW: "world.page"};               // places with a file of their own
const VERDICTS = {"good fit": "Good fit", gap: "Small gap", unsure: "Unsure"};
const SORTS = {best: "Best first", date: "Newest first"};
const STEP = 50, BEST = 60, HOUR = 3600000;                       // BEST: from this match on a job stands under "Best matches"
let key = null, list = null, far = {}, farBad = false, limit = STEP, timer = 0, since = "", doubts = false;       // doubts: show the jobs that may be closed

// ---- storage of this browser: marks per job, and the key when "Remember" is on ----
const store = {
  get(name, other) { try { return JSON.parse(localStorage.getItem(`job-radar.${name}`)) ?? other; } catch { return other; } },
  set(name, value) { try { localStorage.setItem(`job-radar.${name}`, JSON.stringify(value)); } catch { /* private window */ } },
};
let marks = store.get("marks", {});
const kept = store.get("picked", {}), picked = {where: new Set((kept.where ?? []).filter(w => w in PLACES)), verdict: new Set(kept.verdict), role: new Set(kept.role), visa: Boolean(kept.visa), mark: "open", sort: kept.sort === "date" ? "date" : "best"};
const keepPicked = () => store.set("picked", {where: [...picked.where], verdict: [...picked.verdict], role: [...picked.role], visa: picked.visa, sort: picked.sort});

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
function anchor(text, url, cls = "") {
  const a = el("a", text, cls);
  a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer";
  return a;
}
const safe = url => /^https:\/\//.test(url);
const iso = t => new Date(t).toISOString().replace(/\.\d+Z$/, "Z");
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
const isNew = j => !j.open && (j.risen ?? j.first) > since;        // open: it was there already at the first search
const best = j => j.ai?.fit === "strong" || (j.score >= BEST && j.ai?.fit !== "weak");
const standing = j => marks[j.key] ?? (j.applied ? "applied" : "open");      // the kit knows applications too
const VIEWS = {
  open: ["To do", j => standing(j) === "open"], fresh: ["New", j => standing(j) === "open" && isNew(j)],
  applied: ["Applied", j => standing(j) === "applied"], hidden: ["Hidden", j => ["hidden", "closed"].includes(standing(j))],
};

const place = j => ({strong: 0, weak: 2}[j.ai?.fit] ?? 1), inOrder = (a, b) => place(a) - place(b) || b.score - a.score;
const abroad = () => Object.keys(FAR).filter(w => picked.where.has(w));      // jobs abroad: never without their chip
const jobs = () => { const more = abroad().flatMap(w => far[w]?.jobs ?? []); return more.length ? [...list.jobs, ...more].sort(inOrder) : list.jobs; };
function roles() {                                               // the kit's ready CVs that fit jobs on the page: a filter only when there are several
  const all = [...new Set(jobs().map(j => j.cv).filter(Boolean))].sort();
  return all.length > 1 ? all : [];
}
const seen = j => {                                              // jobs from a list of many companies: when was it open for the last time?
  const days = Math.max(0, Math.round((new Date(iso(Date.now()).slice(0, 10)) - new Date(j.confirmed)) / (24 * HOUR)));
  return `seen open ${days === 0 ? "today" : days === 1 ? "yesterday" : `${days} days ago`}`;
};
const posted = j => (j.date || j.first).slice(0, 10);             // some companies give no date: then the day it was found

function mark(job, value) {
  marks = store.get("marks", {});                                // another tab may have changed them
  const next = standing(job) === value ? "open" : value;
  if (next === (job.applied ? "applied" : "open")) delete marks[job.key]; else marks[job.key] = next;
  store.set("marks", marks);
  draw();
}

function card(job) {
  const li = el("li", "", "job"), box = el("div"), h = el("h3", job.title), now = standing(job), [known, named] = job.known ?? [];
  li.append(el("div", String(job.score), `score ${job.verdict.split(" ")[0]}`), box);
  li.firstChild.title = "How close the job is to the jobs you apply to, out of 100";
  if (isNew(job)) h.append(el("span", "New", "new"));
  const at = el("p"), firm = button(job.company, () => { $("search").value = job.company; limit = STEP; draw(); scrollTo(0, 0); $("search").focus(); });
  firm.className = "company"; firm.title = "All jobs of this company";
  at.append(firm, `, ${job.city}${job.where === "EU" ? " (remote in Europe)" : ""}`);
  box.append(h, at);
  box.append(el("p", [VERDICTS[job.verdict], job.date ? `posted ${day(job.date)}` : `found ${day(job.first)}`, job.confirmed && seen(job), now === "closed" && "marked by you as closed"].filter(Boolean).join(", "), "meta"));
  if (job.ai) box.append(labelled(`AI check, ${job.ai.fit} match`, job.ai.summary));
  if (job.like) box.append(labelled("Close to your application", job.like));
  if (job.cv) box.append(labelled("Ready CV in your kit", `${job.cv}, ${{DE: "Germany", IN: "India"}[job.where] ?? "global"}`));
  if (job.skills.length) box.append(labelled(named ? `Your skills, ${known} of ${named} in the ad` : "Your skills", job.skills.join(", ")));
  if (job.missing?.length) box.append(labelled("Not in your kit", job.missing.join(", ")));
  const gaps = [...job.gaps, ...(job.ai ? job.ai.gaps : [])];
  if (gaps.length) box.append(labelled("Gaps", gaps.join(", "), "gaps"));
  if (job.notes.length) box.append(labelled("Good to know", job.notes.join(", ")));
  const others = (job.more ?? []).filter(([, url]) => safe(url));
  if (others.length) {
    const p = labelled("Also open", "");
    others.forEach(([name, url], i) => p.append(i ? ", " : "", anchor(name, url)));
    box.append(p);
  }
  const actions = el("div", "", "actions");
  if (safe(job.url)) actions.append(anchor("Apply", job.url, "main"));
  if (safe(job.second ?? "")) actions.append(anchor("Open at Greenhouse", job.second, "plain"));
  actions.append(
    button(now === "applied" ? "Applied" : "Mark as applied", () => mark(job, "applied"), now === "applied"),
    button(now === "hidden" ? "Hidden" : "Hide", () => mark(job, "hidden"), now === "hidden"),
    button(now === "closed" ? "Not closed" : "Closed", () => mark(job, "closed"), now === "closed"),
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
  $("role").hidden = !roles().length;
  for (const [id, names] of [["where", PLACES], ["verdict", VERDICTS], ["role", Object.fromEntries(roles().map(r => [r, r]))]]) {
    $(id).replaceChildren(...Object.entries(names).map(([v, name]) => button(name, () => {
      if (!picked[id].delete(v)) picked[id].add(v);
      keepPicked();
      limit = STEP; farBad = false; draw();
      if (v in FAR && picked.where.has(v) && !far[v]) loadFar(v);
    }, picked[id].has(v))));
  }
  const active = picked.where.size + picked.verdict.size + roles().filter(r => picked.role.has(r)).length + (picked.where.has("AB") && picked.visa ? 1 : 0);
  $("unfold").textContent = `Filters and order${active ? ` (${active})` : ""}`;
  $("visa").hidden = !picked.where.has("AB");               // worldwide every job has a sign of a visa
  $("visa").replaceChildren(button("Visa help", () => { picked.visa = !picked.visa; keepPicked(); limit = STEP; draw(); }, picked.visa));
  $("mark").replaceChildren(...Object.entries(VIEWS).map(([v, [name, test]]) =>
    button(`${name} ${jobs().filter(test).length}`, () => { picked.mark = v; limit = STEP; draw(); }, picked.mark === v)));
  $("sort").replaceChildren(...Object.entries(SORTS).map(([v, name]) =>
    button(name, () => { picked.sort = v; keepPicked(); limit = STEP; draw(); }, picked.sort === v)));
}

function draw() {
  const focus = document.activeElement?.closest(".chips"), at = focus ? [...focus.children].indexOf(document.activeElement) : -1;
  chips();
  if (at >= 0) focus.children[at]?.focus();
  const words = $("search").value.toLowerCase().split(/\s+/).filter(Boolean);
  const cvs = roles().filter(r => picked.role.has(r));             // a role that left with a new kit hides nothing
  const hits = jobs().filter(j => VIEWS[picked.mark][1](j) && (!picked.where.size || picked.where.has(j.where)) && (!picked.verdict.size || picked.verdict.has(j.verdict)) && (!cvs.length || cvs.includes(j.cv)) && (!picked.visa || j.where !== "AB" || j.visa)
    && words.every(w => [j.title, j.company, j.city, ...j.skills].join(" ").toLowerCase().includes(w)));
  const newest = picked.sort === "date";
  if (newest) hits.sort((a, b) => posted(b).localeCompare(posted(a)));      // the same day: best first
  const away = abroad(), files = away.map(w => far[w]).filter(f => f?.jobs.length), none = away.length > files.length;      // nothing from there yet
  const all = files.reduce((n, f) => n + f.all, 0), here = files.reduce((n, f) => n + f.jobs.length, 0);
  const maybe = ["open", "fresh"].includes(picked.mark) ? hits.filter(j => j.old) : [], sure = hits.filter(j => !maybe.includes(j));
  $("count").textContent = [sure.length ? `${sure.length} ${sure.length === 1 ? "job" : "jobs"}, ${newest ? "newest posting" : "best"} first`
    : maybe.length ? "Only jobs that may be closed match."
    : none ? "" : list.jobs.length ? "No job matches these filters." : "No jobs yet. They appear here after the first search.",
  none ? (away.every(w => far[w]) ? "The jobs abroad come with the next search." : farBad ? "The jobs abroad could not be loaded. Switch the filter off and on to try again." : "The jobs abroad are loading…")
    : all > here ? `Abroad the best ${here} of ${all} are here, at most ten per company` : "",
  sure.length && maybe.length ? `${maybe.length} more may be closed, at the end of the list` : ""].filter(Boolean).join(". ").replace("..", ".");
  const rows = [], now = sure.slice(0, limit), late = doubts ? maybe : [];
  if (newest) rows.push(...now.map(card));
  else for (const [name, test] of [["Best matches", best], ["More jobs", j => !best(j)]]) {
    const cards = now.filter(test).map(card), head = el("li", "", "group");
    head.append(el("h2", `${name}: ${sure.filter(test).length}`));
    if (cards.length) rows.push(head, ...cards);
  }
  if (maybe.length) {
    const head = el("li", "", "group");
    head.append(el("h2", `Maybe closed: ${maybe.length}`), button(doubts ? "Hide them" : "Show them", () => { doubts = !doubts; draw(); }, doubts),
      el("p", "Nobody has seen these jobs open for a week. Many still are.", "meta"));
    rows.push(head, ...late.slice(0, limit).map(card));
  }
  $("jobs").replaceChildren(...rows);
  $("more").hidden = Math.max(sure.length, late.length) <= limit;
  $("held").hidden = !list.held;
  $("silent").hidden = !list.ai_silent;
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

// ---- companies: loaded only when the section is opened ----
let firms = null;
function firmCard(f) {
  const li = el("li"), d = el("details"), s = el("summary", `${f.name} `);
  s.append(el("span", f.trouble || (f.open ? `${f.open} open, ${f.page} on your page` : "no open tech job found"), f.trouble ? "gaps" : "meta"));
  d.append(s, labelled("Read through", f.via.join(", ")));
  if (f.where.length) d.append(labelled("Places", f.where.map(w => PLACES[w]).join(", ")));
  if (f.open) d.append(labelled("Ads in English that do not ask for German", String(f.english)));
  if (safe(f.link)) { const p = el("p"); p.append(anchor("All jobs of this company", f.link)); d.append(p); }
  if (f.hidden.length) {
    const ul = el("ul"), more = f.open - f.page - f.hidden.length;
    for (const [title, city, url, why] of f.hidden) {
      const row = el("li");
      row.append(safe(url) ? anchor(title, url) : title, `, ${city}. Hidden: ${why}`);
      ul.append(row);
    }
    if (more > 0) ul.append(el("li", `and ${more} more`));
    d.append(ul);
  }
  li.append(d);
  return li;
}
function drawFirms() {
  if (!firms) return;
  const words = $("company").value.toLowerCase().split(/\s+/).filter(Boolean), has = text => words.every(w => text.toLowerCase().includes(w));
  const named = firms.filter(f => has(f.name)), hits = [...named, ...firms.filter(f => !has(f.name) && f.hidden.some(h => has(`${f.name} ${h[0]}`)))];
  $("company-count").textContent = !hits.length ? "Not on the list. Tell the agent who looks after Job Radar." : `${hits.length} ${hits.length === 1 ? "company" : "companies"}${hits.length > STEP ? `, the first ${STEP} are shown. Search for a name.` : ""}`;
  $("company-list").replaceChildren(...hits.slice(0, STEP).map(firmCard));
}
async function loadFirms() {
  if (!$("companies").open || firms) return;
  $("company-count").textContent = "Loading…";
  try {
    const now = JSON.parse(await open("companies.page")).companies;
    if (!key) return;                                            // locked in the meantime
    firms = now;
    drawFirms();
  } catch (e) {
    if (key) $("company-count").textContent = e instanceof NotThere ? "The list of companies comes with the next search." : "The list could not be loaded. Close and open this section to try again.";
  }
}

async function status() {
  let text = list.kit ? `Kit from ${day(list.kit)}` : "No kit yet", late = false;
  try {
    const run = JSON.parse(new TextDecoder().decode(await load("run.json")));
    late = Boolean(run.last) && Date.now() - new Date(run.last) > HOUR;
    if (run.last) text = `Last search ${ago(run.last)}${late ? ", the timer does not run" : ""}. ${text}`;
  } catch { /* before the first search */ }
  if (!key) return;
  $("status").textContent = text;
  $("status").classList.toggle("late", late);
}

const absent = e => { if (e instanceof NotThere) return "{\"jobs\":[]}"; throw e; };
const readFar = async w => JSON.parse(await open(FAR[w]).catch(absent));
async function loadFar(w) {                                       // a file of its own, loaded only when somebody wants it
  const now = await readFar(w).catch(() => null);
  if (!key) return;                                              // locked in the meantime
  farBad = !now;
  if (now) far[w] = now;
  draw();
}

async function refresh() {
  const wanted = abroad();
  const [text, more, ...third] = await Promise.all([open("list.page"), open("more.page").catch(absent), ...wanted.map(w => readFar(w).catch(() => null))]);      // more: from lists with jobs of many companies
  if (!key) return;                                              // locked in the meantime
  const now = JSON.parse(text);
  now.jobs = [...now.jobs, ...JSON.parse(more).jobs].sort(inOrder);
  const change = JSON.stringify(now) !== JSON.stringify(list) || third.some((x, i) => x && JSON.stringify(x) !== JSON.stringify(far[wanted[i]]));
  farBad = third.some((x, i) => !x && !far[wanted[i]]);
  list = now; third.forEach((x, i) => { if (x) far[wanted[i]] = x; });
  if (change) draw();
  await status();
}

async function enter(k, remember) {
  key = k;
  const now = Date.now();
  let [before, last] = store.get("visits", ["", store.get("visit", "")]);
  if (now - new Date(last || 0) > HOUR) before = last;            // a reload within one hour belongs to the same visit
  since = before && before < iso(now - 24 * HOUR) ? before : iso(now - 24 * HOUR);          // New: since the visit before, at least the last 24 hours
  await refresh();
  if (remember) { store.set("remember", true); await saveKey(k); }
  store.set("visits", [before, iso(now)]);
  $("gate").hidden = true; $("app").hidden = false; $("lock").hidden = false;
  $("password").value = "";
  clearInterval(timer);
  timer = setInterval(() => { if (!document.hidden) refresh().catch(() => {}); }, 5 * 60000);
}

function lock() {
  key = list = firms = null; far = {};
  clearInterval(timer);
  $("jobs").replaceChildren(); $("held").replaceChildren(); $("count").textContent = $("status").textContent = $("ad-text").textContent = $("ad-title").textContent = "";
  for (const id of ["dropped", "boards"]) $(id).querySelector("ul").replaceChildren();
  $("search").value = $("company").value = $("company-count").textContent = "";
  $("company-list").replaceChildren(); $("companies").open = false;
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
$("companies").addEventListener("toggle", loadFirms);
$("company").addEventListener("input", drawFirms);
$("search").addEventListener("input", () => { limit = STEP; draw(); });
$("more").addEventListener("click", () => { limit += STEP; draw(); });
$("unfold").addEventListener("click", () => { $("unfold").setAttribute("aria-expanded", $("choices").classList.toggle("open")); });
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
