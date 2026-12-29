# Job Radar

Reads the official job lists of more than 950 companies every 15 to 20 minutes, slower ones every hour or two, and two open job lists for companies without such a list, compares every new job with a private skills file (the "kit") and shows the good matches on a website that opens only with a password.

- Places: Germany and India, plus remote jobs open to Europe. Jobs on site in the rest of the EU, the United Kingdom, Switzerland, Norway, Iceland and the Emirates stand under a filter of their own, never in the normal list, in a mail or in the AI check. The same holds for ten countries outside Europe, where a job needs a sign that a visa is possible. Outsourcing firms only with their jobs in Germany and remote jobs.
- Sources: the public job lists of Greenhouse, Ashby, Lever and the systems in `radar/sites.py`, plus the open lists of some company sites. Large sites that name every job in their sitemap are read from there (`PORTALS` and `TITLED` in `radar/sites.py`): the page of a job is opened once, and only when its title fits. The companies are in `data/companies.txt`. Two lists hold jobs of many companies: [arbeitnow.com](https://www.arbeitnow.com) (Germany) and [freehire.me](https://freehire.me) (career portals that no reader here can read, never copies from job platforms). In India and in the rest of Europe only the companies in `data/index.txt` are asked for there, worldwide only those of them that stand in `data/sponsors.txt`. A job that the company's own list knows is never shown from these two.
- This repository is public, the personal part is not: kit, matches and job texts are encrypted with the password `RADAR_KEY`. Results appear only on the locked website and, if you want, by e-mail.

## Branches

|Branch|Content|
|---|---|
|`main`|Program, company list, tests with a made-up kit|
|`kit`|The newest kit, encrypted|
|`state`|The memory. Files ending with `.enc` or `.page` are encrypted, the others hold public job ids and technical data|

## Set-up (once)

1. **Password.** Create a random one with 40 or more characters in a password manager. Settings → Secrets and variables → Actions → New repository secret, name `RADAR_KEY`. Keep a copy: it also opens the website, and without it nothing can be opened again.
2. **Website.** Settings → Pages → "Deploy from a branch", branch `main`, folder `/docs`. The address is `https://OWNER.github.io/REPOSITORY/`.
3. **Start.** Actions → scan → Run workflow, mode `setup`. Now the website opens with the password and shows an empty list. Then mode `doctor`: tests every company address.
4. **Kit.** The agent that looks after the kit follows `KIT_SENDER.md`. The first list needs mode `first`, once.
5. **Timer.** The first search creates the environment `timer`. Settings → Environments → `timer` → tick "Wait timer", enter 15 minutes → "Save protection rules". Then Actions → timer → Run workflow, once. Every round of this workflow waits there for 15 minutes, then starts the next round and a search. It needs no other service and no token.
6. **AI check (optional).** Secret `ANTHROPIC_API_KEY`, with a monthly limit in the Claude Console. Try it with mode `ai-test`. New jobs are checked at once, the other jobs on the page step by step (`ai` in `config.yaml`). A job is checked again only when the kit changes a skill that its ad names, or the years, the German level, the permit or the degree.

7. **E-mail (optional).** With these four secrets every strong match also comes as an e-mail, plus a daily list at 07:30:

   |Name|Value for Gmail|
   |---|---|
   |`MAIL_HOST`|`smtp.gmail.com`|
   |`MAIL_USER`|the address that sends|
   |`MAIL_PASSWORD`|an app password (Google account → Security → 2-Step Verification → App passwords)|
   |`MAIL_TO`|the address that receives|

   An app password opens the whole mailbox. A second mail account only for sending is safer.

## The website

`docs/` is a plain page without any job in it. It loads the encrypted list from the branch `state` and opens it in your browser. The password is never sent or stored. "Remember on this device" keeps a key in the browser that cannot be exported; "Lock" deletes it.

The number of a job says how close it is to the jobs the owner of the kit applies to (`radar/match.py`). It is learned from the kit, so a new kit changes the order by itself. A job stands under "Applied" when it is the job of an application in the kit: nearly the text of the saved ad, or the same company with the same long title. When the kit has ready CVs, every job names the one that fits, and a filter shows the jobs of one CV. A job that is open in several cities is one entry with a link to every posting. The section "Companies" at the end of the page names every company that is searched, how it is read, and why an open job is hidden. The marks "Applied" and "Hidden" that you set yourself are saved only in that browser. A new result can take five minutes to appear, because GitHub keeps files that long in its cache.

The filter "Rest of Europe, Dubai" loads a file of its own, written every three hours: the best 400 jobs, at most ten per company. Ads that refuse a visa, ask for the right to work or for another language than English stay hidden. "Visa help" shows only the jobs whose ad offers help with a visa or with moving, and those of companies in `data/sponsors.txt`: names from the public lists of visa sponsors in the United Kingdom and the Netherlands. A company that is not in this file may still help.

The filter "Worldwide with visa" loads another file: jobs in the USA, Canada, Australia, New Zealand, Singapore, Japan, South Korea, Hong Kong, Taiwan and Malaysia, again the best 400, at most ten per company. A job stands there only with a sign that a visa is possible: the ad offers help with a visa or moving, or the company sponsored work visas in that country before (`data/sponsors.txt`, with the source and date of every list). Ads that refuse a visa, or ask for a citizen or a clearance, stay hidden, and so do jobs that are only remote. For the Asian countries and New Zealand there is no list, so only the words of the ad count. That a company sponsored before does not mean that it will for this job: ask before you spend much time on it.

All websites of one GitHub account share the storage of the browser. Do not publish code from strangers on another website of this account.

**Closed jobs.** A job leaves when two complete readings of its list do not name it any more. Lists that come in pages are read completely every 6 to 24 hours (`full_hours` in `config.yaml`). freehire.me also names jobs that are closed, so:

- Jobs from test portals of companies are left out (`TEST_PORTAL` in `radar/sites.py`).
- Where it is possible, the program asks the company's own system once a day whether the job is open (`links` in `config.yaml`, `sources.still_open()`). Only a clear answer closes a job, never a refusal or an error.
- The other jobs say when they were last seen open. After seven days without a sign they stand apart under "Maybe closed".
- The button "Closed" puts a job away that is closed all the same. Like all marks it is kept only in this browser.

## Modes of the workflow

|Mode|What it does|
|---|---|
|`normal`|One search. This is what the timer starts|
|`setup`|Creates the memory for this password; sends a test mail if mail is set up|
|`doctor`|Tests all company addresses that the last search did not read, each with its robots.txt, for the systems in `radar/sites.py` also a text and a link. The robots.txt of Greenhouse, Ashby and Lever is checked every time. Result in `doctor.tsv` on branch `state`|
|`first`|First reading: one ranked list of open jobs instead of a flood|
|`dry-run`|Mails what the last eight days would have given, changes nothing (needs e-mail)|
|`accept-kit`|Uses a kit that was held back|
|`ai-test`|Asks the AI about 40 stored jobs; the answers come by mail or on the website|

## When something is wrong

The program opens an issue with a neutral title and closes it when the trouble is over.

|Issue|What to do|
|---|---|
|Job search is failing|Open the linked run. The log shows the kind of error and the line of code|
|Kit needs attention|The reason stands on the website. The search goes on with the last good kit|
|E-mail is failing|Check the four mail secrets. Waiting mails are not lost|
|Timer does not run|Is the wait timer of the environment `timer` set to 15 minutes (set-up, step 5)? Then start the workflow `timer` once by hand. Until then GitHub's own schedule starts some searches|
|No new jobs|Start mode `doctor`|

**Password lost:** set a new `RADAR_KEY`, start `setup`, send the kit again, start `first`. The old memory is gone.

## Work on the program

```bash
python3 -m pip install -r requirements.txt pytest && python3 -m pytest -q tests
```

`CLAUDE.md` holds the rules for agents, a faster way to run the tests, the browser test and the measurement of the order.

Logs of this repository are public. Never print titles, matches, skills or error messages; print the kind of an error only.
