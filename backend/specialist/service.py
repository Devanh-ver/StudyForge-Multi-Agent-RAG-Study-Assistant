"""Independent specialist service. Start separately: python -m backend.specialist.service"""
import logging
from fastapi import FastAPI, HTTPException
from backend.models.schemas import AZARequest, AZAResponse
from backend.specialist.verifier import verify_payload
from backend.logging_config import configure_logging

configure_logging();log=logging.getLogger(__name__)
app=FastAPI(title="Study Assistant Specialist",version="1.0.0")

@app.get("/health")
def health():return {"status":"ready","protocol":"AZA/1"}

@app.post("/v1/messages",response_model=AZAResponse)
def receive(message: AZARequest):
    if message.task!="verify_quiz":raise HTTPException(400,"Unsupported AZA task")
    try:result=verify_payload(message.payload)
    except Exception as exc:
        log.exception("Specialist failed message %s",message.message_id)
        return AZAResponse(message_id=message.message_id,status="error",result={"error":str(exc),"human_review_required":True})
    return AZAResponse(message_id=message.message_id,status="ok",result=result)

if __name__=="__main__":
    import uvicorn
    uvicorn.run("backend.specialist.service:app",host="127.0.0.1",port=8765)
