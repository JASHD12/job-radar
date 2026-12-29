// Browser test of the website, by hand: python3 tests/web/data.py /tmp/list && node tests/web/test.js /tmp/list /tmp/shots
// Needs Playwright with Chromium. No network: every address is answered from the folder.
const {chromium, devices} = require("playwright"), fs = require("fs"), path = require("path");
const [, , data, shots] = process.argv, DOCS = path.join(__dirname, "../../docs"), PW = "only-for-tests-0123456789-0123456789-abcdef";
const SITE = "https://example.github.io/job-radar/", STATE = "https://raw.githubusercontent.com/example/job-radar/state/";
const TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}, HOUR = 3600000;
let bad = 0;
const ok = (name, good) => { if (!good) bad++; console.log(good ? "ok  " : "BAD ", name); };
const flat = s => s.replace(/\s+/g, " ").trim();

async function world(browser, options = {}, change = {}) {
  const c = await browser.newContext({ignoreHTTPSErrors: true, acceptDownloads: true, ...options}), other = [], errors = [], asked = [];
  await c.route("**/*", r => {
    const u = r.request().url(), headers = {"access-control-allow-origin": "*"};
    const f = u.startsWith(SITE) ? path.join(DOCS, u.slice(SITE.length).split("?")[0] || "index.html") : u.startsWith(STATE) ? path.join(data, u.slice(STATE.length)) : other.push(u) && null;
    if (u.startsWith(STATE)) asked.push(path.basename(f));
    const body = f && (change[path.basename(f)]?.() ?? (fs.existsSync(f) ? fs.readFileSync(f) : null));
    return body ? r.fulfill({body, contentType: TYPES[path.extname(f)] || "application/octet-stream", headers}) : r.fulfill({status: 404, body: "", headers});
  });
  const p = await c.newPage(); p.setDefaultTimeout(8000);
  p.on("pageerror", e => errors.push(e.message));
  p.on("console", m => { if (m.type() === "error" && !/404/.test(m.text())) errors.push(m.text()); });
  await p.goto(SITE);
  return {c, p, other, errors, asked};
}
async function enter(p, password, remember) {
  await p.fill("#password", password);
  if (remember) await p.check("#remember");
  await p.click("text=Open");
}
const number = async p => parseInt(await p.innerText("#count"));
const views = async p => flat(await p.innerText("#mark"));

async function main(b) {
  const {c, p, other, errors, asked} = await world(b, {viewport: {width: 1200, height: 900}}), jobs = p.locator("#jobs > .job"), first = jobs.first();
  ok("locked page shows no job", !(await p.innerText("body")).includes("Engineer"));
  await enter(p, PW + "x"); await p.waitForSelector("text=does not open the list"); ok("wrong password", await p.isHidden("#app"));
  await enter(p, PW, true); await p.waitForSelector("#jobs .job");
  ok("50 jobs at first", await jobs.count() === 50); ok("one job of the kit is applied already", await views(p) === "To do 70 New 10 Applied 1 Hidden 0");
  ok("count", await number(p) === 70); await p.click("#more"); ok("more", await jobs.count() === 70);
  const points = await jobs.evaluateAll(x => x.filter(e => !e.innerText.includes("AI check")).map(e => [+e.querySelector(".score").textContent, e.querySelector("h3").textContent]));
  const second_file = points.findIndex(x => x[1].includes("Data Engineer from a list")); ok("a job of the second file stands in order " + JSON.stringify(points.slice(Math.max(0, second_file - 1), second_file + 2)), second_file >= 0 && points.every((x, i) => !i || x[0] <= points[i - 1][0]));
  ok("last seen open", (await jobs.filter({hasText: "Data Engineer from a list"}).innerText()).includes("seen open yesterday") && !(await first.innerText()).includes("seen open"));
  const groups = await p.locator("#jobs h2").allInnerTexts(), order = await p.locator("#jobs > li").evaluateAll(x => x.map(e => e.className === "group" ? "G" : e.innerText.includes("AI check, strong match") || +e.querySelector(".score").textContent >= 60 ? "b" : "m").join(""));
  ok("groups " + groups, /^Gb+Gm+$/.test(order) && groups[0] === `Best matches: ${order.match(/b/g).length}` && groups[1] === `More jobs: ${order.match(/m/g).length}`);
  const text = flat(await jobs.filter({hasText: "Full-Stack Entwickler (m/w/d)"}).first().innerText());
  ok("ready CV of the kit", /Ready CV in your kit: Software Engineer, (Germany|India|global) /.test(text));
  ok("skills and missing skills", text.includes("Your skills, 2 of 4 in the ad: Python, Kafka") && text.includes("Not in your kit: Scala, Elm"));
  ok("nearest application", flat(await jobs.filter({hasText: /Backend Engineer/}).first().innerText()).includes("Close to your application: Backend Engineer, Oak Example"));
  ok("html in a title stays text", await p.locator("#jobs img").count() === 0 && await p.locator("h3", {hasText: "<img src=x"}).count() > 0);
  ok("javascript link is no link", await p.locator('#jobs a[href^="javascript"]').count() === 0 && await p.locator("#jobs a.main").count() === 69);
  const second = p.locator("#jobs a", {hasText: "Open at Greenhouse"}); ok("second way to a posting", await second.count() === 1 && await second.getAttribute("href") === "https://job-boards.greenhouse.io/embed/job_app?for=x&token=id2");
  const city = p.locator("#jobs p a"); ok("second city has its own link", await city.count() === 1 && await city.innerText() === "Pune, India" && await city.getAttribute("href") === "https://example.com/70");
  await p.click("#companies > summary"); await p.waitForSelector("#company-list > li"); ok("companies", (await p.innerText("#company-count")) === "10 companies");
  const firm = p.locator("#company-list > li"); await p.fill("#company", "staff engineer"); ok("a hidden job finds its company", await firm.count() === 1); await firm.locator("summary").click();
  const why = flat(await firm.innerText()); ok("reason of a hidden job " + why, /^Birch Example \d+ open, \d+ on your page Read through: Ashby/.test(why) && why.includes("Staff Engineer, ") && why.includes("Hidden: 8+ years") && why.includes("Hidden: the title is no software"));
  ok("html in a hidden title stays text", await firm.locator("img").count() === 0 && await firm.locator('a[href^="javascript"]').count() === 0 && await firm.locator('a[href="https://example.com/80"]').count() === 1);
  await p.fill("#company", "rowan"); ok("a board with problems says so", flat(await firm.innerText()).includes("cannot be read since"));
  await p.fill("#company", "hazel"); ok("a company without a job", flat(await firm.innerText()).includes("no open tech job found"));
  await p.fill("#company", "nobody"); ok("an unknown company", await firm.count() === 0 && (await p.innerText("#company-count")).startsWith("Not on the list")); await p.fill("#company", "");
  await firm.first().locator("summary").click(); await p.locator("#companies").screenshot({path: shots + "/firms.png"}); await p.click("#companies > summary");
  const today = new Date(new Date().toDateString()), date = s => { const d = new Date(`${s} ${today.getFullYear()}`); if (d > today) d.setFullYear(d.getFullYear() - 1); return +d; };
  const dates = async () => (await jobs.evaluateAll(x => x.map(e => e.querySelector(".meta").textContent.match(/(?:posted|found) (\d+ \w+)/)[1]))).map(date), falls = d => d.every((x, i) => !i || x <= d[i - 1]);
  const mixed = await dates(); await p.click("#sort >> text=Newest first"); const sorted = await dates();
  ok("newest first", !falls(mixed) && falls(sorted) && sorted[0] === +today && await p.locator("#jobs h2").count() === 0 && (await p.innerText("#count")) === "70 jobs, newest posting first");
  await p.screenshot({path: shots + "/newest.png"}); await p.reload(); await p.waitForSelector("#jobs .job"); ok("the order stays after a reload", falls(await dates()) && await p.locator('#sort [aria-pressed="true"]').innerText() === "Newest first");
  await p.evaluate(() => localStorage.setItem("job-radar.picked", '{"where":["XX"],"sort":"date"}')); await p.reload(); await p.waitForSelector("#jobs .job"); ok("a filter of another version hides nothing", await number(p) === 70);
  await p.click("#sort >> text=Best first"); ok("back to best first", await p.locator("#jobs h2").count() === 2);
  await p.click("#where >> text=India"); const n = await number(p); ok("filter place", n > 0 && n < 70);
  await p.click("#verdict >> text=Small gap"); const both = await number(p); ok("both filters", both < n);
  await p.reload(); await p.waitForSelector("#jobs .job"); ok("filters stay after a reload", await number(p) === both);
  await p.click("#where >> text=India"); await p.click("#verdict >> text=Small gap");
  await p.click("#role >> text=Machine Learning Engineer"); const ml = await number(p); await p.reload(); await p.waitForSelector("#jobs .job");
  ok("filter ready CV, also after a reload", ml > 0 && ml < 70 && await number(p) === ml && (await jobs.allInnerTexts()).every(x => flat(x).includes("Ready CV in your kit: Machine Learning Engineer, ")) && await p.locator("#role button").count() === 2);
  await p.click("#role >> text=Machine Learning Engineer"); await p.fill("#search", "cedar kafka"); ok("search", await number(p) === 14);
  await p.fill("#search", "zzz"); ok("nothing found", (await p.innerText("#count")).startsWith("No job matches")); await p.fill("#search", "");
  const far = p.locator("#where >> text=Rest of Europe, Dubai"), files = () => asked.filter(f => f === "abroad.page").length, line = () => p.innerText("#count");
  ok("jobs abroad are not even loaded", files() === 0 && !(await views(p)).includes("83") && await p.isHidden("#visa")); await far.click(); await p.waitForSelector("text=at most ten per company");
  ok("jobs abroad " + await line(), await line() === "13 jobs, best first. Abroad the best 13 of 15 are here, at most ten per company" && files() === 1 && await views(p) === "To do 83 New 10 Applied 1 Hidden 0");
  const card = flat(await jobs.filter({hasText: "Pine Example"}).innerText()); ok("sponsor on the card", card.includes("London") && card.includes("on the public list of visa sponsors (UK)") && card.includes("Software Engineer, global"));
  await p.screenshot({path: shots + "/abroad.png"}); await p.click("text=Visa help"); ok("filter visa help", await number(p) === 3 && (await jobs.allInnerTexts()).every(x => /visa/.test(x)));
  await p.click("#where >> text=Germany"); ok("the visa filter hides nothing in Germany", await number(p) > 3); await p.click("#where >> text=Germany");
  await p.reload(); await p.waitForSelector("text=at most ten per company"); ok("the filters abroad stay after a reload", await number(p) === 3 && files() === 2);
  await p.click("text=Visa help"); await p.click("#mark >> text=New"); ok("nothing new abroad: " + await line(), (await line()).startsWith("No job matches these filters. Abroad the best 13")); await p.click("#mark >> text=To do");
  await far.click(); ok("without the filter the list is as before", await number(p) === 70 && await views(p) === "To do 70 New 10 Applied 1 Hidden 0" && await p.isHidden("#visa"));
  const wide = p.locator("#where >> text=Worldwide with visa"), wides = () => asked.filter(f => f === "world.page").length; ok("worldwide is not loaded", wides() === 0);
  await wide.click(); await p.waitForFunction(() => document.querySelectorAll("#jobs > .job").length === 3); const us = flat(await jobs.filter({hasText: "worldwide 0"}).innerText());
  ok("worldwide " + await line(), await line() === "3 jobs, best first" && wides() === 1 && await p.isHidden("#visa") && us.includes("Austin, TX, USA") && us.includes("has sponsored work visas before (USA)") && await jobs.filter({hasText: "the ad offers help with a visa"}).count() === 1);
  await p.screenshot({path: shots + "/world.png"}); await far.click(); await p.waitForFunction(() => document.querySelectorAll("#jobs > .job").length === 16); ok("both far places", (await line()).startsWith("16 jobs, best first. Abroad the best 16 of 18"));
  await p.reload(); await p.waitForFunction(() => document.querySelectorAll("#jobs > .job").length === 16); ok("both stay after a reload", true); await far.click(); await wide.click(); ok("and leave again", await number(p) === 70);
  await first.getByRole("button", {name: "Mark as applied"}).click(); await first.getByRole("button", {name: "Hide"}).click(); ok("marks", /^To do 68 New \d+ Applied 2 Hidden 1$/.test(await views(p)));
  await p.click("#mark >> text=Applied"); await jobs.filter({hasText: "Backend Engineer 6"}).getByRole("button", {name: "Applied"}).click(); await p.click("#mark >> text=To do");
  ok("an application of the kit can be put back", /^To do 69 New \d+ Applied 1 Hidden 1$/.test(await views(p)));
  const gone = flat(await first.locator("h3").innerText()); await first.getByRole("button", {name: "Closed", exact: true}).click(); ok("closed by hand", /^To do 68 New \d+ Applied 1 Hidden 2$/.test(await views(p))); await p.click("#mark >> text=Hidden");
  const put = jobs.filter({hasText: "marked by you as closed"}); ok("closed stands under Hidden", await put.count() === 1 && flat(await put.locator("h3").innerText()).startsWith(gone.replace(/ ?New$/, ""))); await put.getByRole("button", {name: "Not closed"}).click(); await p.click("#mark >> text=To do");
  ok("not closed after all", /^To do 69 New \d+ Applied 1 Hidden 1$/.test(await views(p)));
  const firmName = await first.locator("button.company").innerText(); await first.locator("button.company").click(); ok("all jobs of a company", await p.inputValue("#search") === firmName && (await jobs.locator("button.company").allInnerTexts()).every(x => x === firmName) && await number(p) > 1); await p.fill("#search", "");
  ok("wide screen shows all filters", await p.isHidden("#unfold") && await p.isVisible("#where") && await p.isVisible("#sort"));
  await first.getByRole("button", {name: "Ad text"}).click(); await p.waitForSelector("#ad-save:visible"); ok("ad text is text", (await p.innerText("#ad-text")).includes("<script>"));
  const [d] = await Promise.all([p.waitForEvent("download"), p.click("#ad-save")]); ok("download", /^jobs_.*\.txt$/.test(d.suggestedFilename())); await p.click("#ad-close");
  await jobs.filter({has: p.locator("h3", {hasText: /\(m\/w\/d\)(?! \d)/})}).getByRole("button", {name: "Ad text"}).click(); await p.waitForSelector("text=is not stored"); ok("missing ad text", true); await p.click("#ad-close");
  const before = await views(p); await p.reload(); await p.waitForSelector("#jobs .job"); ok("everything stays after a reload, also New", await views(p) === before && !before.includes("New 0"));
  ok("password not stored", !(await p.evaluate(() => JSON.stringify(localStorage))).includes("only-for"));
  ok("key cannot be exported", await p.evaluate(() => new Promise(r => { const o = indexedDB.open("job-radar", 1); o.onsuccess = () => { const g = o.result.transaction("keys").objectStore("keys").get("page"); g.onsuccess = () => { o.result.close(); r(g.result.extractable); }; }; })) === false);
  ok("no sideways scroll", await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await p.screenshot({path: shots + "/desktop.png"});
  await far.click(); await p.waitForSelector("text=at most ten per company"); const loaded = files();
  await p.click("#lock"); ok("lock", await p.isVisible("#gate") && !(await p.innerText("body")).includes("Engineer"));
  await enter(p, PW); await p.waitForSelector("text=at most ten per company"); ok("the lock empties the jobs abroad too", files() === loaded + 1); await p.click("#lock");
  await p.reload(); await p.waitForTimeout(500); ok("still locked after a reload", await p.isVisible("#gate")); await p.screenshot({path: shots + "/gate.png"});
  ok("no script from ads ran", !(await p.evaluate(() => window.hacked))); ok("no other address called " + other, other.length === 0); ok("no errors " + errors.join(" | "), errors.length === 0);
  await c.close();
}
async function phone(b) {
  const {deviceScaleFactor, defaultBrowserType, ...small} = devices["iPhone 13"], m = await world(b, {...small, colorScheme: "dark"});
  await enter(m.p, PW); await m.p.waitForSelector("#jobs .job"); ok("phone: no sideways scroll", await m.p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await m.p.screenshot({path: shots + "/phone.png"});
  const top = await m.p.locator("#jobs > .job").first().boundingBox(); ok("phone: a job on the first screen " + Math.round(top.y), top.y < 480 && await m.p.isHidden("#where") && await m.p.isVisible("#mark"));
  await m.p.click("#unfold"); await m.p.click("#where >> text=India"); ok("phone: filters unfold", (await m.p.innerText("#unfold")).endsWith("(1)") && await m.p.getAttribute("#unfold", "aria-expanded") === "true"); await m.p.screenshot({path: shots + "/phone-filters.png"});
  await m.p.reload(); await m.p.waitForTimeout(400); ok("phone: not remembered without the tick", await m.p.isVisible("#gate")); ok("phone: no errors " + m.errors, m.errors.length === 0); await m.c.close();
}
async function late(b) {                                          // a list in the old form, a search that stands still, a visit two days ago
  const old = await world(b, {}, {"list.page": () => fs.readFileSync(path.join(data, "old.page")), "run.json": () => JSON.stringify({last: new Date(Date.now() - 5 * HOUR).toISOString()})});
  await old.p.evaluate(t => localStorage.setItem("job-radar.visit", JSON.stringify(t)), new Date(Date.now() - 48 * HOUR).toISOString()); await old.p.reload();
  await enter(old.p, PW); await old.p.waitForSelector("#jobs .job"); await old.p.waitForSelector("#status.late");
  ok("old list opens", await number(old.p) === 71 && old.errors.length === 0); ok("late search is told", (await old.p.innerText("#status")).startsWith("Last search 5 h ago, the timer does not run."));
  ok("no filter without ready CVs", await old.p.isHidden("#role"));
  await old.p.click("#where >> text=Rest of Europe, Dubai"); await old.p.waitForSelector("text=at most ten per company"); ok("jobs abroad next to an old list", await number(old.p) === 13 && old.errors.length === 0);
  let times = 0; const none = await world(b, {}, {"abroad.page": () => ["", Buffer.from("broken")][times++]}); await enter(none.p, PW); await none.p.waitForSelector("#jobs .job");
  const chip = none.p.locator("#where >> text=Rest of Europe, Dubai"); await chip.click(); await none.p.waitForSelector("text=come with the next search"); ok("no file yet", (await none.p.innerText("#count")) === "The jobs abroad come with the next search.");
  await none.p.reload(); await enter(none.p, PW); await none.p.waitForSelector("text=could not be loaded"); await chip.click(); await chip.click(); await none.p.waitForSelector("text=at most ten per company");
  ok("a broken file can be loaded again", await number(none.p) === 13 && none.errors.length === 0); await none.c.close();
  const doubt = await world(b, {}, {"more.page": () => fs.readFileSync(path.join(data, "doubt.page"))}); await enter(doubt.p, PW); await doubt.p.waitForSelector("#jobs .job");
  const heads = async () => (await doubt.p.locator("#jobs h2").allInnerTexts()).at(-1), unsure = doubt.p.locator("#jobs > .job", {hasText: /in doubt [23]/});
  ok("jobs in doubt wait at the end", await heads() === "Maybe closed: 2" && await unsure.count() === 0 && (await doubt.p.innerText("#count")) === "70 jobs, best first. 2 more may be closed, at the end of the list");
  await doubt.p.click("text=Show them"); ok("and can be opened", await unsure.count() === 2 && (await doubt.p.locator("#jobs > .job").last().innerText()).includes("seen open 9 days ago"));
  await doubt.p.locator("#jobs > .group").last().scrollIntoViewIfNeeded(); await doubt.p.screenshot({path: shots + "/doubt.png"});
  await doubt.p.click("#sort >> text=Newest first"); ok("also with the newest first", (await doubt.p.locator("#jobs > .job").last().innerText()).includes("in doubt") && await doubt.p.locator("#jobs h2").count() === 1);
  await doubt.p.fill("#search", "in doubt 2"); ok("only a job in doubt", (await doubt.p.innerText("#count")) === "Only jobs that may be closed match." && doubt.errors.length === 0); await doubt.c.close();
  const silent = await world(b, {}, {"list.page": () => fs.readFileSync(path.join(data, "silent.page"))}); await enter(silent.p, PW); await silent.p.waitForSelector("#jobs .job");
  ok("notice when Claude is silent", await silent.p.isVisible("#silent") && silent.errors.length === 0); await silent.c.close();
  ok("no notice without need", await old.p.isHidden("#silent") && await old.p.isHidden("#held"));
  const visits = await old.p.evaluate(() => JSON.parse(localStorage.getItem("job-radar.visits"))); ok("the visit before is kept", Date.now() - new Date(visits[0]) > 47 * HOUR && Date.now() - new Date(visits[1]) < HOUR); await old.c.close();
}
(async () => {
  const b = await chromium.launch();
  for (const part of [main, phone, late]) await part(b).catch(e => ok(`${part.name}: ${e.message.split("\n")[0]}`, false));
  await b.close(); console.log(bad ? `${bad} BAD` : "all good"); process.exit(bad ? 1 : 0);
})();
