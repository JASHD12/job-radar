# Job Radar

Reads the official job lists of more than 300 companies every 15 minutes, compares every new job with a private skills file (the "kit") and sends an e-mail for each good match.

- Places: Germany and India, startups only in Germany, plus remote jobs open to Europe.
- Sources: the public job lists of Greenhouse, Ashby, Lever and SmartRecruiters. The companies are in `data/companies.txt`.
- This repository is public, the personal part is not: kit, matches and job texts are encrypted with the password `RADAR_KEY`. Results leave the program only by e-mail.

## Branches

|Branch|Content|
|---|---|
|`main`|Program, company list, tests with a made-up kit|
|`kit`|The newest kit, encrypted|
|`state`|The memory. Files ending with `.enc` are encrypted, the others hold public job ids and technical data|

## Set-up (once)

1. **Password.** Create a random one with 40 or more characters in a password manager. Settings → Secrets and variables → Actions → New repository secret, name `RADAR_KEY`. Keep a copy: without it nothing can be opened again.
2. **E-mail.** Four more secrets on the same page:

   |Name|Value for Gmail|
   |---|---|
   |`MAIL_HOST`|`smtp.gmail.com`|
   |`MAIL_USER`|the address that sends|
   |`MAIL_PASSWORD`|an app password (Google account → Security → 2-Step Verification → App passwords)|
   |`MAIL_TO`|the address that receives|

   An app password opens the whole mailbox. A second mail account only for sending is safer.
3. **Start.** Actions → scan → Run workflow, mode `setup`. A test mail arrives. Then mode `doctor`: tests every company address.
4. **Kit.** The agent that looks after the kit follows `KIT_SENDER.md`. The first list needs mode `first`, once.
5. **Timer.** GitHub → Settings → Developer settings → Fine-grained tokens: only this repository, permission "Actions: Read and write", one year. Then one job at cron-job.org:

   |Field|Value|
   |---|---|
   |URL|`https://api.github.com/repos/OWNER/REPOSITORY/actions/workflows/scan.yml/dispatches`|
   |Schedule|every hour at minutes 3, 18, 33, 48|
   |Method|POST|
   |Headers|`Authorization: Bearer TOKEN`, `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`, `Content-Type: application/json`|
   |Body|`{"ref":"main"}`|

   The test run must answer 204 (or 200). Put the last day of the token into `timer_token_expires` in `config.yaml`.
6. **AI check (optional).** Secret `ANTHROPIC_API_KEY`, with a monthly limit in the Claude Console. Try it with mode `ai-test`.

## Modes of the workflow

|Mode|What it does|
|---|---|
|`normal`|One search. This is what the timer starts|
|`setup`|Creates the memory for this password and sends a test mail|
|`doctor`|Tests all company addresses, result in `doctor.tsv` on branch `state`|
|`first`|First reading: one ranked list of open jobs instead of a flood|
|`dry-run`|Mails what the last eight days would have given, changes nothing|
|`accept-kit`|Uses a kit that was held back|
|`ai-test`|Asks the AI about 40 stored jobs and mails the answers|

## When something is wrong

The program opens an issue with a neutral title and closes it when the trouble is over.

|Issue|What to do|
|---|---|
|Job search is failing|Open the linked run. The log shows the kind of error and the line of code|
|Kit needs attention|The reason is in your mailbox. The search goes on with the last good kit|
|E-mail is failing|Check the four mail secrets. Waiting mails are not lost|
|Timer stopped|Look at cron-job.org: is the job switched off or the token too old? A backup timer runs every two hours|
|No new jobs|Start mode `doctor`|

**Password lost:** set a new `RADAR_KEY`, start `setup`, send the kit again, start `first`. The old memory is gone.

## Work on the program

```bash
python3 -m pip install -r requirements.txt pytest && python3 -m pytest -q tests
```

Logs of this repository are public. Never print titles, matches, skills or error messages; print the kind of an error only.
