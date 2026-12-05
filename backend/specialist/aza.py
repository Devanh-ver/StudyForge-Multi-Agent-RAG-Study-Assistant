"""AZA/1 contract: JSON over HTTP POST /v1/messages; see docs/AZA_PROTOCOL.md."""
from datetime import datetime, timezone
import uuid
import requests
from backend.config import get_settings
from backend.models.schemas import AZARequest, AZAResponse

def verify_with_specialist(bundle: dict,evidence: list[dict]) -> dict:
    cfg=get_settings();message_id=str(uuid.uuid4())
    request=AZARequest(message_id=message_id,task="verify_quiz",created_at=datetime.now(timezone.utc).isoformat(),
      payload={"bundle":{"title":bundle["title"],"notes":bundle["notes"],"questions":bundle["questions"]},
        "evidence":[e.model_dump() if hasattr(e,"model_dump") else e for e in evidence]})
    try:
        response=requests.post(cfg.specialist_url.rstrip("/")+"/v1/messages",json=request.model_dump(),timeout=cfg.specialist_timeout_seconds)
        response.raise_for_status();parsed=AZAResponse.model_validate(response.json())
        if parsed.message_id!=message_id:raise ValueError("AZA specialist response message_id mismatch")
        if parsed.status!="ok":return {"status":"error","human_review_required":True,"error":parsed.result}
        return parsed.result
    except Exception as exc:
        return {"status":"unavailable","human_review_required":True,"error":str(exc),"protocol":"AZA/1"}
