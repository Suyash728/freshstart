"""Gmail mailbox provider for live inbox verification."""

from __future__ import annotations

import base64
import email
import hashlib
from email.policy import default as default_policy
from pathlib import Path

import httpx

from app.agents.schemas import Email
from app.config import get_settings
from app.mailbox.base import MailboxProvider


class GmailMailbox(MailboxProvider):
    """Fetches messages from user's Gmail inbox and spam folders via REST API."""

    name = "gmail"

    def __init__(self, token_path: str | Path | None = None) -> None:
        self.token_path = Path(token_path or get_settings().google_token_path).expanduser()

    def _get_access_token(self) -> str | None:
        if not self.token_path.exists():
            return None
        try:
            import json

            data = json.loads(self.token_path.read_text(encoding="utf-8"))
            return data.get("access_token") or data.get("token")
        except Exception:
            return None

    def list_messages(self, limit: int = 50) -> list[Email]:
        """Fetch unread or recent messages from INBOX and SPAM."""
        token = self._get_access_token()
        if not token:
            print(f"NOT CONFIGURED: Gmail OAuth token not found at {self.token_path}")
            return []

        headers = {"Authorization": f"Bearer {token}"}
        emails: list[Email] = []

        try:
            # Query INBOX and SPAM messages
            resp = httpx.get(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages",
                headers=headers,
                params={"maxResults": limit, "q": "label:INBOX OR label:SPAM"},
                timeout=10.0,
            )
            if resp.status_code != 200:
                print(f"Gmail API error: {resp.status_code} - {resp.text}")
                return []

            msg_list = resp.json().get("messages", [])
            for item in msg_list:
                msg_id = item["id"]
                raw_resp = httpx.get(
                    f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{msg_id}",
                    headers=headers,
                    params={"format": "raw"},
                    timeout=10.0,
                )
                if raw_resp.status_code != 200:
                    continue

                raw_data = raw_resp.json()
                raw_bytes = base64.urlsafe_b64decode(raw_data.get("raw", ""))
                parsed = email.message_from_bytes(raw_bytes, policy=default_policy)

                subject = str(parsed.get("Subject", "No Subject"))
                sender = str(parsed.get("From", "unknown@sender.local"))
                sender_domain = sender.split("@")[-1].replace(">", "").strip().lower()
                date_str = str(parsed.get("Date", ""))

                body = ""
                if parsed.is_multipart():
                    for part in parsed.walk():
                        if part.get_content_type() == "text/plain":
                            body = part.get_content()
                            break
                else:
                    body = parsed.get_content()

                label_ids = raw_data.get("labelIds", [])
                folder = "SPAM" if "SPAM" in label_ids else "INBOX"

                h_dict: dict[str, str] = {}
                for k, v in parsed.items():
                    h_dict[k] = str(v)

                msg_hash = hashlib.sha256(
                    f"{subject}|{sender}|{date_str}|{body}".encode()
                ).hexdigest()

                emails.append(
                    Email(
                        id=msg_id,
                        message_hash=msg_hash,
                        subject=subject,
                        sender=sender,
                        sender_domain=sender_domain,
                        date=date_str,
                        body=body[:50000],
                        headers=h_dict,
                        folder=folder,
                        source="gmail",
                    )
                )
        except Exception as exc:
            print(f"Error fetching messages from Gmail: {exc}")

        return emails
