# For the agent that looks after the kit

After every change of the kit, send the whole kit once. You need write access to the contents of this repository, but no password.

```bash
python3 -m pip install -r requirements.txt
```

```bash
python3 -m radar kit send /path/to/kit.zip
```

A folder works as well as a zip. The command keeps only what the matching needs, removes contact details, encrypts the rest on your computer and puts it on the branch `kit`.

|Answer|Meaning|
|---|---|
|`sent`|Done. The next search checks the kit, usually within 15 minutes|
|`no change`|This kit is there already|
|`not sent: ...`|The kit cannot be read. The reason follows. Fix it and send again|

The next search uses the new kit for everything: it judges the stored jobs of the last 30 days again and sorts the list anew. What the order learns from:

- `content/*.yaml` with `meta.company`, `meta.role` and `meta.ad` (the file name of its saved ad): every application. Jobs close to them move up. So send the kit after every new application, too
- the saved ads `jobs_*.txt`: skills that stand in them count more. When at least 30 applications and at least half of them name their ad, only these ads count. All others are a sample of the market: name them in no application. In a kit without `meta.ad` all ads count
- an open job leaves the list "To do" when it is the job of an application: nearly the text of the saved ad, or the same company with the same long title. So save the whole ad, not a summary
- ready CVs: `content/*.yaml` with `meta.generic: true`, `meta.role_cv` (a short key), `meta.role` (its name) and `meta.market` (`germany_fulltime`, `india` or `global`). Every job names the one that fits its title. A new key works by itself when the name in `meta.role` stands in the job title
- `skills_bank.yaml` and `experience_bank.yaml`: which skills are proven, in which job, and so for how many years. The AI check compares these years with the ad. For that, `companies` of a skill must hold the `id` of a job, or `tools` of the job must name the skill

Rules:

- **Never commit, attach or upload the kit itself.** This repository is public. Only the command above may send it.
- Send only a complete kit. A kit that lost many skills or whole files is held back, and the search goes on with the last good one.
- Do not change the branches `kit` and `state` by hand.
