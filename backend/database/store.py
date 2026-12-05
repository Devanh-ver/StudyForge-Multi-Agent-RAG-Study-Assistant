import json
import sqlite3
from datetime import datetime, timezone
from typing import Any
from backend.config import get_settings

def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()

def connect() -> sqlite3.Connection:
    path = get_settings().path(get_settings().database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    return db

def init_db() -> None:
    with connect() as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS documents (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE,
          page_count INTEGER NOT NULL, chunk_count INTEGER NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY, status TEXT NOT NULL, document_ids TEXT NOT NULL,
          bundle TEXT, error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS approvals (
          job_id TEXT PRIMARY KEY, status TEXT NOT NULL, reviewer TEXT NOT NULL,
          comment TEXT NOT NULL, content TEXT, updated_at TEXT NOT NULL,
          FOREIGN KEY(job_id) REFERENCES jobs(id)
        );
        CREATE TABLE IF NOT EXISTS workflow_runs (
          id TEXT PRIMARY KEY, job_id TEXT NOT NULL, status TEXT NOT NULL,
          n8n_status TEXT, email_status TEXT, receipt_status TEXT, details TEXT NOT NULL,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        """)

def row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row else None

def list_documents() -> list[dict[str, Any]]:
    with connect() as db:
        return [dict(r) for r in db.execute("SELECT * FROM documents ORDER BY created_at DESC")]

def get_document(doc_id: str) -> dict[str, Any] | None:
    with connect() as db:
        return row_dict(db.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone())

def save_document(doc: dict[str, Any]) -> None:
    with connect() as db:
        db.execute("INSERT OR IGNORE INTO documents VALUES(?,?,?,?,?,?)",
                   (doc["id"],doc["name"],doc["sha256"],doc["page_count"],doc["chunk_count"],doc["created_at"]))

def create_job(job_id: str, document_ids: list[str]) -> None:
    now=utcnow()
    with connect() as db:
        db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?)",(job_id,"queued",json.dumps(document_ids),None,None,now,now))

def update_job(job_id: str, status: str, bundle: dict[str,Any] | None=None, error: str | None=None) -> None:
    with connect() as db:
        db.execute("UPDATE jobs SET status=?,bundle=COALESCE(?,bundle),error=?,updated_at=? WHERE id=?",
                   (status,json.dumps(bundle,ensure_ascii=False) if bundle is not None else None,error,utcnow(),job_id))

def get_job(job_id: str) -> dict[str, Any] | None:
    with connect() as db:
        row=db.execute("SELECT * FROM jobs WHERE id=?",(job_id,)).fetchone()
    if not row: return None
    out=dict(row)
    out["document_ids"]=json.loads(out["document_ids"])
    out["bundle"]=json.loads(out["bundle"]) if out["bundle"] else None
    return out

def set_approval(job_id: str,status: str,reviewer: str,comment: str,content: dict[str,Any] | None) -> None:
    with connect() as db:
        db.execute("INSERT INTO approvals VALUES(?,?,?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET status=excluded.status,reviewer=excluded.reviewer,comment=excluded.comment,content=excluded.content,updated_at=excluded.updated_at",
          (job_id,status,reviewer,comment,json.dumps(content,ensure_ascii=False) if content else None,utcnow()))
        db.execute("UPDATE jobs SET status=?,updated_at=? WHERE id=?",("approved" if status=="approved" else "rejected",utcnow(),job_id))

def get_approval(job_id: str) -> dict[str,Any] | None:
    with connect() as db:
        row=db.execute("SELECT * FROM approvals WHERE job_id=?",(job_id,)).fetchone()
    if not row:return None
    out=dict(row);out["content"]=json.loads(out["content"]) if out["content"] else None
    return out

def save_workflow(run: dict[str,Any]) -> None:
    now=utcnow()
    with connect() as db:
        db.execute("INSERT INTO workflow_runs VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET status=excluded.status,n8n_status=excluded.n8n_status,email_status=excluded.email_status,receipt_status=excluded.receipt_status,details=excluded.details,updated_at=excluded.updated_at",
          (run["id"],run["job_id"],run["status"],run.get("n8n_status"),run.get("email_status"),run.get("receipt_status"),json.dumps(run.get("details",{}),ensure_ascii=False),run.get("created_at",now),now))

def list_workflows(job_id: str | None=None) -> list[dict[str,Any]]:
    with connect() as db:
        rows=db.execute("SELECT * FROM workflow_runs WHERE job_id=? ORDER BY created_at DESC",(job_id,)).fetchall() if job_id else db.execute("SELECT * FROM workflow_runs ORDER BY created_at DESC").fetchall()
    result=[]
    for row in rows:
        item=dict(row);item["details"]=json.loads(item["details"]);result.append(item)
    return result
