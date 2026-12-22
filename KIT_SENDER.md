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

- `content/*.yaml` with `meta.company` and `meta.role`: every application. Jobs close to them move up. So send the kit after every new application, too
- the saved ads `jobs_*.txt`: skills that stand in them count more. And a job with the same text as a saved ad leaves the list "To do" when the kit has an application at that company. So save the whole ad, not a summary
- `skills_bank.yaml` and `experience_bank.yaml`: which skills are proven, in which job, and so for how many years. The AI check compares these years with the ad. For that, `companies` of a skill must hold the `id` of a job, or `tools` of the job must name the skill

Rules:

- **Never commit, attach or upload the kit itself.** This repository is public. Only the command above may send it.
- Send only a complete kit. A kit that lost many skills or whole files is held back, and the search goes on with the last good one.
- Do not change the branches `kit` and `state` by hand.
