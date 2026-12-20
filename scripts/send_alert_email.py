"""Email the owner that a scheduled pipeline run did not complete.

Failures were filed as a GitHub issue only, and GitHub does not email anyone
about an issue the Actions bot opens unless they watch the repository with
"All activity". The pipeline failed for 16 days in December 2026 and nobody
was told. This sends the same alert to MAIL_TO over the Morning Brief's SMTP
account.

Environment: SMTP_USERNAME, SMTP_PASSWORD, MAIL_TO (required; missing ones
skip cleanly), SMTP_HOST, SMTP_PORT, MAIL_FROM (optional), RUN_URL, OUTCOME,
ISSUE_URL, FAILURE_REASON_FILE (the reason run_pipeline wrote, if any).
Never fails the job: a broken mailer must not hide the original failure.
"""
import os
import smtplib
import ssl
import sys
from email.mime.text import MIMEText


def compose(outcome: str, run_url: str, issue_url: str, reason: str) -> tuple:
    subject = ("AURA pipeline was cancelled" if outcome == "cancelled"
               else "AURA pipeline failed: nothing was published")
    lines = [subject + ".", ""]
    if reason:
        lines += ["Why:", reason, ""]
    lines += [f"Run: {run_url}"]
    if issue_url:
        lines += [f"Alert issue: {issue_url}"]
    lines += ["", "You get at most one of these a day while the failures continue, "
              "and the alert issue closes itself on the next run that publishes."]
    return subject, "\n".join(lines)


def main() -> int:
    username = os.environ.get("SMTP_USERNAME", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "").strip()
    mail_to = os.environ.get("MAIL_TO", "").strip()
    if not (username and password and mail_to):
        print("[alert-email] SMTP_USERNAME / SMTP_PASSWORD / MAIL_TO not all set; skipping.")
        return 0
    reason = ""
    path = os.environ.get("FAILURE_REASON_FILE", "")
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            reason = fh.read().strip()[:2000]
    subject, body = compose(os.environ.get("OUTCOME", "failure"), os.environ.get("RUN_URL", ""),
                            os.environ.get("ISSUE_URL", ""), reason)
    message = MIMEText(body, "plain", "utf-8")
    mail_from = os.environ.get("MAIL_FROM", "").strip() or username
    message["Subject"], message["From"], message["To"] = subject, mail_from, mail_to
    host = (os.environ.get("SMTP_HOST") or "smtp.gmail.com").strip()
    port = int(os.environ.get("SMTP_PORT") or 587)
    context = ssl.create_default_context()
    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=context, timeout=30) as server:
                server.login(username, password)
                server.sendmail(mail_from, [mail_to], message.as_string())
        else:
            with smtplib.SMTP(host, port, timeout=30) as server:
                server.starttls(context=context)
                server.login(username, password)
                server.sendmail(mail_from, [mail_to], message.as_string())
    except Exception as exc:
        print(f"[alert-email] send failed ({type(exc).__name__}).")
        return 0
    print("[alert-email] sent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
