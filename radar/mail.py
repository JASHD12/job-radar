"""E-mails: plain text over SMTP. Optional: without the four secrets the website shows everything."""
import email.message, email.utils, os, re, smtplib, ssl

FIELDS = ("MAIL_HOST", "MAIL_USER", "MAIL_PASSWORD", "MAIL_TO")


def ready():
    return all((os.environ.get(f) or "").strip() for f in FIELDS)


def line(s, n=150):
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]", " ", str(s))).strip()[:n]


def connect(host, port):
    if port == 465:
        return smtplib.SMTP_SSL(host, port, timeout=30, context=ssl.create_default_context())
    s = smtplib.SMTP(host, port, timeout=30)
    s.starttls(context=ssl.create_default_context())
    return s


def send(mails):
    """[(id, subject, text, {file name: text})] -> ids that went out. Raises nothing: the rest stays waiting."""
    host, user, password, to = ((os.environ.get(f) or "").strip() for f in FIELDS)
    host, _, port = host.partition(":")
    sender, sent = user if "@" in user else to, []
    if not mails:
        return sent
    try:
        with connect(host, int(port or 465)) as s:
            s.login(user, password.replace(" ", "") if host.endswith("gmail.com") else password)       # Google shows app passwords with spaces
            for name, subject, text, files in mails:
                text = text.encode("utf-8", "replace").decode()
                m = email.message.EmailMessage()
                m["Subject"], m["From"], m["To"] = line(subject), f"Job Radar <{sender}>", to
                m["Date"], m["Message-ID"] = email.utils.formatdate(), f"<{name}@job-radar.invalid>"
                m.set_content(text)
                for file, content in files.items():
                    m.add_attachment(content.encode("utf-8", "replace").decode(), filename=file)
                s.send_message(m)
                sent.append(name)
    except Exception as e:
        print("mail not possible:", type(e).__name__)
    return sent
