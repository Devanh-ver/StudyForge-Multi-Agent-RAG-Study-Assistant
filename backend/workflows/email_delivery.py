import email
from email.message import EmailMessage
import imaplib
import logging
import smtplib
import time
import uuid
from datetime import datetime, timezone
from backend.config import get_settings

log=logging.getLogger(__name__)

def send_approved_email(recipient: str,job_id: str,content: dict) -> dict:
    cfg=get_settings();required=[cfg.smtp_host,cfg.smtp_username,cfg.smtp_password,cfg.smtp_from]
    if not all(required):return {"status":"not_configured","error":"SMTP_HOST/USERNAME/PASSWORD/FROM required","message_id":None}
    msg=EmailMessage();message_id=f"<{uuid.uuid4()}@study-assistant.local>"
    msg["Subject"]=f"Approved study material: {content.get('title','Study material')}";msg["From"]=cfg.smtp_from;msg["To"]=recipient;msg["Message-ID"]=message_id
    lines=[f"Approved by teacher. Job: {job_id}","",content.get("title","Study material"),"",content.get("summary","")]
    for note in content.get("notes",[]):
        lines.extend(["",note.get("heading","Notes"),note.get("content","")])
        lines.extend([f"Source: {c.get('document')} p. {c.get('page')}" for c in note.get("citations",[])])
    for q in content.get("questions",[]):
        lines.extend(["",q.get("question","")])
        lines.extend([f"  {i+1}. {option}" for i,option in enumerate(q.get("options",[]))])
        lines.append(f"Answer: {q.get('correct_index',0)+1}. {q.get('explanation','')}")
        lines.extend([f"Source: {c.get('document')} p. {c.get('page')}" for c in q.get("citations",[])])
    msg.set_content("\n".join(lines))
    try:
        with smtplib.SMTP(cfg.smtp_host,cfg.smtp_port,timeout=25) as server:
            server.ehlo()
            if cfg.smtp_starttls:server.starttls();server.ehlo()
            server.login(cfg.smtp_username,cfg.smtp_password)
            server.send_message(msg)
        return {"status":"sent","message_id":message_id,"recipient":recipient,"verified":False}
    except Exception as exc:
        log.exception("SMTP delivery failed job=%s",job_id)
        return {"status":"failed","error":str(exc),"message_id":message_id,"verified":False}

def verify_imap_receipt(message_id: str,timeout_seconds: int | None=None) -> dict:
    cfg=get_settings();timeout_seconds=timeout_seconds or cfg.email_verify_timeout_seconds
    if not all([cfg.imap_host,cfg.imap_username,cfg.imap_password]):
        return {"status":"not_configured","verified":False,"message":"IMAP mailbox credentials are required to verify receipt"}
    deadline=time.monotonic()+timeout_seconds;last_error=None
    while time.monotonic()<deadline:
        try:
            with imaplib.IMAP4_SSL(cfg.imap_host,cfg.imap_port) as mailbox:
                mailbox.login(cfg.imap_username,cfg.imap_password)
                status,_=mailbox.select(cfg.imap_folder)
                if status!="OK":raise RuntimeError(f"Could not select IMAP folder {cfg.imap_folder}")
                status,data=mailbox.search(None,"HEADER","Message-ID",message_id)
                if status=="OK" and data and data[0]:
                    ids=data[0].split();latest=ids[-1]
                    status,parts=mailbox.fetch(latest,"(RFC822.HEADER)")
                    if status=="OK":
                        header=email.message_from_bytes(parts[0][1]);return {"status":"received","verified":True,"message_id":message_id,"mailbox":cfg.imap_username,"subject":header.get("Subject"),"folder":cfg.imap_folder}
        except Exception as exc:
            last_error=str(exc);log.warning("IMAP receipt check attempt failed: %s",exc)
        time.sleep(min(3,max(0,deadline-time.monotonic())))
    return {"status":"not_found" if not last_error else "error","verified":False,"message_id":message_id,"error":last_error or f"Message not found within {timeout_seconds}s"}
