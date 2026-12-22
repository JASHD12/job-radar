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

Rules:

- **Never commit, attach or upload the kit itself.** This repository is public. Only the command above may send it.
- Send only a complete kit. A kit that lost many skills or whole files is held back, and the search goes on with the last good one.
- Do not change the branches `kit` and `state` by hand.
