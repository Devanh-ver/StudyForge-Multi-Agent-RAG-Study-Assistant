"""n8n callback endpoint for recording execution results."""
import secrets
from fastapi import APIRouter, Header, HTTPException
from backend.config import get_settings
from backend.database import store

router=APIRouter()

@router.post("/api/n8n/record")
def record_n8n_result(event: dict,x_workflow_secret: str | None=Header(default=None)):
    expected=get_settings().n8n_webhook_secret
    if not expected or not secrets.compare_digest(expected,x_workflow_secret or ""):
        raise HTTPException(401,"Workflow secret is invalid")
    if event.get("event")!="n8n_received":raise HTTPException(422,"Unsupported n8n callback event")
    run_id=event.get("run_id")
    if not run_id:raise HTTPException(422,"run_id is required to record an application workflow")
    runs=store.list_workflows();run=next((r for r in runs if r["id"]==run_id),None)
    if not run:raise HTTPException(404,"Workflow run not found")
    run["n8n_status"]="recorded"
    run["details"]["n8n_callback"]={"execution_id":event.get("execution_id"),"result":event.get("result"),"received_at":event.get("received_at")}
    store.save_workflow(run)
    return {"recorded":True,"run_id":run_id}
