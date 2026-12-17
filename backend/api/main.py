import logging
import secrets
import uuid
from contextlib import asynccontextmanager
from fastapi import BackgroundTasks, FastAPI, File, Header, HTTPException, UploadFile
from backend.api.n8n import router as n8n_router
from backend.agents.document_analyzer import DocumentAnalyzerAgent
from backend.agents.quiz_evaluator import QuizEvaluatorAgent
from backend.config import get_settings
from backend.database import store
from backend.logging_config import configure_logging
from backend.models.schemas import ApprovalRequest, GenerateRequest, QuizSubmission, WorkflowRequest
from backend.workflows.graph import run_generation
from backend.workflows.n8n_client import trigger_n8n
from backend.workflows.email_delivery import send_approved_email, verify_imap_receipt

configure_logging();log=logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    store.init_db();yield

app=FastAPI(title="Study Material & Quiz Generator",version="1.0.0",lifespan=lifespan)
app.include_router(n8n_router)

def run_job(job_id: str,topic: str,document_ids: list[str]):
    try:
        state=run_generation(job_id,topic,document_ids)
        store.update_job(job_id,state.get("status","failed"),state.get("bundle"),state.get("error"))
    except Exception as exc:
        log.exception("Generation job failed id=%s",job_id);store.update_job(job_id,"failed",error=str(exc))

def run_email_workflow(run_id: str,job_id: str,recipient: str):
    job=store.get_job(job_id);approval=store.get_approval(job_id)
    run={"id":run_id,"job_id":job_id,"status":"running","details":{}}
    if not job or not approval or approval["status"]!="approved":
        run.update(status="blocked",details={"error":"Teacher approval is required before distribution"});store.save_workflow(run);return
    content=approval["content"] or job["bundle"]
    if not content:
        run.update(status="failed",details={"error":"No approved content stored"});store.save_workflow(run);return
    # Notify n8n of an approved distribution request. n8n records this execution.
    n8n=trigger_n8n({"event":"approved_distribution","run_id":run_id,"job_id":job_id,"recipient":recipient,"content":content})
    run["n8n_status"]=n8n["status"]
    mail=send_approved_email(recipient,job_id,content);run["email_status"]=mail["status"]
    receipt=verify_imap_receipt(mail["message_id"]) if mail.get("status")=="sent" and mail.get("message_id") else {"status":"not_attempted","verified":False,"message":"Email was not sent"}
    run["receipt_status"]=receipt["status"]
    complete=mail.get("status")=="sent" and receipt.get("verified") is True
    run["status"]="verified" if complete else "unverified"
    run["details"]={"n8n":n8n,"email":mail,"receipt":receipt};store.save_workflow(run)

@app.get("/health")
def health():return {"status":"ok","llm_configured":bool(get_settings().llm_api_key),"n8n_configured":bool(get_settings().n8n_webhook_url)}

@app.post("/api/documents")
async def upload_document(file: UploadFile=File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):raise HTTPException(400,"Only PDF files are accepted")
    data=await file.read()
    try:return DocumentAnalyzerAgent().ingest(file.filename,data)
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:
        log.exception("Document ingestion failed");raise HTTPException(500,f"Document ingestion failed: {exc}") from exc

@app.get("/api/documents")
def documents():return store.list_documents()

@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: str):
    doc=store.get_document(doc_id)
    if not doc:raise HTTPException(404,"Document not found")
    from backend.rag.vector_store import get_vector_store
    get_vector_store().remove_document(doc_id)
    path=get_settings().path(get_settings().upload_dir)/f"{doc_id}.pdf"
    if path.exists():path.unlink()
    with store.connect() as db:db.execute("DELETE FROM documents WHERE id=?",(doc_id,))
    return {"deleted":doc_id}

@app.post("/api/generate",status_code=202)
def generate(body: GenerateRequest,background: BackgroundTasks):
    topic=body.topic.strip();document_ids=body.document_ids
    if not topic or len(topic)>300:raise HTTPException(422,"Topic must be 1–300 characters")
    if not document_ids:raise HTTPException(422,"Select at least one uploaded document")
    known={d["id"] for d in store.list_documents()}
    missing=set(document_ids)-known
    if missing:raise HTTPException(404,f"Unknown documents: {', '.join(sorted(missing))}")
    job_id=str(uuid.uuid4());store.create_job(job_id,document_ids);background.add_task(run_job,job_id,topic,document_ids)
    return {"job_id":job_id,"status":"queued"}

@app.get("/api/jobs")
def jobs():
    with store.connect() as db:rows=db.execute("SELECT id FROM jobs ORDER BY created_at DESC LIMIT 100").fetchall()
    return [store.get_job(r["id"]) for r in rows]

@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    item=store.get_job(job_id)
    if not item:raise HTTPException(404,"Job not found")
    item["approval"]=store.get_approval(job_id);return item

def assert_reviewer(x_approval_token: str | None):
    configured=get_settings().approval_token
    if configured and not secrets.compare_digest(configured,x_approval_token or ""):
        raise HTTPException(401,"Teacher approval token is invalid")

@app.post("/api/jobs/{job_id}/approval")
def approval(job_id: str,body: ApprovalRequest,x_approval_token: str | None=Header(default=None)):
    assert_reviewer(x_approval_token)
    job=store.get_job(job_id)
    if not job:raise HTTPException(404,"Job not found")
    if not job["bundle"]:raise HTTPException(409,"There is no generated content to review")
    status="approved" if body.decision=="approve" else "rejected"
    content=body.edited_content if body.edited_content is not None else job["bundle"]
    if status=="approved":
        try:QuizEvaluatorAgent().validate_bundle(content)
        except Exception as exc:raise HTTPException(422,f"Approved content schema is invalid: {exc}") from exc
        original={e["id"] for e in job["bundle"].get("evidence",[])}
        for item in content.get("notes",[])+content.get("questions",[]):
            citations=item.get("citations",[])
            if not citations:raise HTTPException(422,"Every note and quiz question requires at least one source citation")
            if any(c.get("chunk_id") not in original for c in citations):raise HTTPException(422,"Citation references evidence outside the generated source passages")
        # Always retain a teacher sign-off; specialist warnings are visible in the approval record/UI.
    store.set_approval(job_id,status,body.reviewer,body.comment,content if status=="approved" else None)
    return {"job_id":job_id,"status":status,"reviewer":body.reviewer}

@app.post("/api/jobs/{job_id}/quiz/submit")
def submit_quiz(job_id: str,body: QuizSubmission):
    job=store.get_job(job_id)
    if not job or not job["bundle"]:raise HTTPException(404,"Generated quiz not found")
    return QuizEvaluatorAgent().grade(job["bundle"],body.answers)

@app.post("/api/workflows/email",status_code=202)
def start_email(body: WorkflowRequest,background: BackgroundTasks):
    approval=store.get_approval(body.job_id)
    if not approval or approval["status"]!="approved":raise HTTPException(409,"Teacher approval is required before emailing")
    recipient=body.recipient or get_settings().email_test_recipient
    if not recipient or "@" not in recipient:raise HTTPException(422,"Configure a valid test recipient")
    run_id=str(uuid.uuid4());store.save_workflow({"id":run_id,"job_id":body.job_id,"status":"queued","details":{}})
    background.add_task(run_email_workflow,run_id,body.job_id,recipient)
    return {"run_id":run_id,"status":"queued"}

@app.get("/api/workflows")
def workflows(job_id: str | None=None):return store.list_workflows(job_id)
