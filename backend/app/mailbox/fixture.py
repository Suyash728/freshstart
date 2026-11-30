"""Fixture mailbox provider reading .eml files from fixtures/mailbox."""

from __future__ import annotations

import email
from email import policy
from email.message import EmailMessage
from pathlib import Path

from app.agents.schemas import Email
from app.mailbox.base import MailboxProvider


def _extract_domain(sender: str) -> str:
    """Extract domain from an email address like 'HR <hr@example.com>'."""
    if "@" in sender:
        domain = sender.split("@")[-1].replace(">", "").strip()
        return domain.lower()
    return ""


def _extract_body(msg: EmailMessage) -> str:
    """Extract body text with a hard 5 MB safety truncation."""
    body_parts: list[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            cdispo = str(part.get("Content-Disposition", ""))
            is_text = ctype == "text/plain" and "attachment" not in cdispo
            is_html = ctype == "text/html" and "attachment" not in cdispo and not body_parts
            if is_text or is_html:
                try:
                    payload = part.get_content()
                    if isinstance(payload, str):
                        body_parts.append(payload)
                except Exception:
                    pass
    else:
        try:
            payload = msg.get_content()
            if isinstance(payload, str):
                body_parts.append(payload)
        except Exception:
            raw_payload = msg.get_payload(decode=True)
            if raw_payload:
                body_parts.append(raw_payload.decode(errors="replace"))

    body = "\n".join(body_parts) if body_parts else ""
    # Truncate at 5 MB for safety without crashing
    max_len = 5 * 1024 * 1024
    if len(body) > max_len:
        body = body[:max_len]
    return body


def parse_eml_file(path: Path, default_folder: str = "INBOX") -> Email:
    """Parse an .eml file into a normalized Email model."""
    raw_bytes = path.read_bytes()
    # 5 MB cap on raw file read
    if len(raw_bytes) > 5 * 1024 * 1024:
        raw_bytes = raw_bytes[: 5 * 1024 * 1024]

    msg = email.message_from_bytes(raw_bytes, policy=policy.default)

    subject = str(msg.get("Subject", "") or "").strip()
    sender = str(msg.get("From", "") or "").strip()
    date_str = str(msg.get("Date", "") or "").strip()
    sender_domain = _extract_domain(sender)
    body = _extract_body(msg)

    headers: dict[str, str] = {}
    for k, v in msg.items():
        headers[k] = str(v)

    folder = default_folder
    if (
        "Spam" in path.parts
        or "spam" in path.parts
        or headers.get("X-Folder", "").lower() == "spam"
    ):
        folder = "SPAM"

    msg_id = headers.get("Message-ID", "")
    if not msg_id:
        msg_id = path.stem

    msg_hash = Email.compute_hash(sender, subject, date_str, body)

    return Email(
        id=msg_id.strip("<>").strip(),
        message_hash=msg_hash,
        subject=subject,
        sender=sender,
        sender_domain=sender_domain,
        date=date_str,
        body=body,
        headers=headers,
        folder=folder,
    )


class FixtureMailbox(MailboxProvider):
    """Loads emails from fixture .eml files on disk."""

    name = "fixture"

    def __init__(self, root_dir: str | Path = "./fixtures/mailbox"):
        self.root_dir = Path(root_dir)

    def list_messages(self) -> list[Email]:
        if not self.root_dir.exists():
            return []
        emails: list[Email] = []
        for path in sorted(self.root_dir.rglob("*.eml")):
            try:
                emails.append(parse_eml_file(path))
            except Exception:
                continue
        return emails

    def get_message(self, message_id: str) -> Email | None:
        for em in self.list_messages():
            if em.id == message_id:
                return em
        return None
