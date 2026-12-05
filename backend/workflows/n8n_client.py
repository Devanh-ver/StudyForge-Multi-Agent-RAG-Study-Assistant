import logging
import requests
from backend.config import get_settings

log=logging.getLogger(__name__)

def trigger_n8n(payload: dict) -> dict:
    cfg=get_settings()
    if not cfg.n8n_webhook_url:return {"status":"not_configured","verified":False,"message":"N8N_WEBHOOK_URL is empty"}
    headers={"Content-Type":"application/json"}
    if cfg.n8n_webhook_secret:headers["X-Workflow-Secret"]=cfg.n8n_webhook_secret
    try:
        webhook_payload={**payload,"event":payload.get("event","approved_distribution")}
        webhook_payload.setdefault("job_id",payload.get("job_id"))
        response=requests.post(cfg.n8n_webhook_url,json=webhook_payload,headers=headers,timeout=15);response.raise_for_status()
        try:body=response.json()
        except ValueError:return {"status":"unverified","http_status":response.status_code,"response":response.text[:1000],"verified":False}
        if body.get("accepted") is not True or body.get("application_recorded") is not True:
            return {"status":"unverified","http_status":response.status_code,"response":body,"verified":False}
        return {"status":"recorded","http_status":response.status_code,"response":body,"verified":True}
    except Exception as exc:
        log.exception("n8n trigger failed")
        return {"status":"failed","error":str(exc),"verified":False}
