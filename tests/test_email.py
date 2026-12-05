from backend.workflows.email_delivery import verify_imap_receipt

def test_receipt_verification_does_not_claim_success_without_mailbox(monkeypatch):
    from backend.config import get_settings
    cfg=get_settings();monkeypatch.setattr(cfg,"imap_host","");monkeypatch.setattr(cfg,"imap_username","");monkeypatch.setattr(cfg,"imap_password","")
    result=verify_imap_receipt("<missing@example.test>",timeout_seconds=1)
    assert result["status"]=="not_configured" and result["verified"] is False
