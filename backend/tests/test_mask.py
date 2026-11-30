"""Tests for PII masking helper."""

from __future__ import annotations

from app.config import mask


def test_mask_redacts_sensitive_indian_pii() -> None:
    raw = (
        "Send Aadhaar 1234 5678 9012, PAN ABCDE1234F, IFSC HDFC0001234, "
        "phone +91 9876543210, UPI hrfees@ybl, acct 12345678901234."
    )
    out = mask(raw)
    assert "1234 5678 9012" not in out
    assert "ABCDE1234F" not in out
    assert "HDFC0001234" not in out
    assert "9876543210" not in out
    assert "hrfees@ybl" not in out
    assert "12345678901234" not in out
    assert "[REDACTED_AADHAAR]" in out
    assert "[REDACTED_PAN]" in out
    assert "[REDACTED_IFSC]" in out
    assert "[REDACTED_PHONE]" in out
    assert "[REDACTED_UPI]" in out
    assert "[REDACTED_BANK]" in out


def test_mask_preserves_corporate_emails() -> None:
    raw = "Offer sent from careers@infosys.com for role SDE-1"
    assert mask(raw) == raw


def test_mask_keeps_bank_email_addresses_but_masks_upi() -> None:
    """Edge case: '@sbi.co.in' is an email domain, '@sbi' alone is a UPI handle."""
    from app.config import mask

    out = mask("Alert from s11-otp@sbi.co.in; pay to scam.pay@sbi or hr@ybl now")
    assert "s11-otp@sbi.co.in" in out
    assert "scam.pay@sbi" not in out and "hr@ybl" not in out
