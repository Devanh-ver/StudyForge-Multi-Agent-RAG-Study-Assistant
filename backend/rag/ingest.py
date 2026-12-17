import hashlib
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
import pymupdf
from backend.config import get_settings
from backend.database import store
from backend.rag.vector_store import get_vector_store

def extract_pages(pdf_bytes: bytes) -> list[dict[str, object]]:
    if not pdf_bytes: raise ValueError("The uploaded PDF is empty.")
    try: doc=pymupdf.open(stream=pdf_bytes,filetype="pdf")
    except Exception as exc: raise ValueError(f"Could not open PDF: {exc}") from exc
    pages=[]
    for index,page in enumerate(doc):
        text=page.get_text("text").strip()
        if text: pages.append({"page":index+1,"text":text})
    if not pages: raise ValueError("No extractable text found. Scanned PDFs need OCR before upload.")
    return pages

def chunk_pages(pages: list[dict[str, object]], size: int | None=None, overlap: int | None=None) -> list[dict[str, object]]:
    cfg=get_settings(); size=size or cfg.chunk_size; overlap=cfg.chunk_overlap if overlap is None else overlap
    if size < 100 or overlap < 0 or overlap >= size: raise ValueError("Invalid chunk size/overlap configuration.")
    chunks=[]
    for page in pages:
        text=re.sub(r"\s+"," ",str(page["text"])).strip()
        if not text: continue
        # Prefer sentence and paragraph boundaries while retaining page provenance.
        sentences=re.split(r"(?<=[.!?])\s+|\n+",str(page["text"]))
        current=""
        for sentence in sentences:
            sentence=re.sub(r"\s+"," ",sentence).strip()
            if not sentence: continue
            if current and len(current)+len(sentence)+1>size:
                chunks.append({"id":str(uuid.uuid4()),"page":int(page["page"]),"text":current.strip()})
                current=(current[-overlap:] + " " if overlap else "")+sentence
            else: current=(current+" "+sentence).strip()
            while len(current)>size:
                cut=current.rfind(" ",0,size)
                if cut<1:cut=size
                chunks.append({"id":str(uuid.uuid4()),"page":int(page["page"]),"text":current[:cut].strip()})
                current=(current[max(0,cut-overlap):]).strip()
        if current: chunks.append({"id":str(uuid.uuid4()),"page":int(page["page"]),"text":current})
    return chunks

def analyze_pdf(name: str, pdf_bytes: bytes) -> dict[str, object]:
    digest=hashlib.sha256(pdf_bytes).hexdigest()
    existing=next((d for d in store.list_documents() if d["sha256"]==digest),None)
    if existing:return {**existing,"duplicate":True}
    pages=extract_pages(pdf_bytes); chunks=chunk_pages(pages)
    doc_id=str(uuid.uuid4()); clean_name=Path(name).name
    doc_meta={"id":doc_id,"name":clean_name,"sha256":digest,"page_count":max(int(p["page"]) for p in pages),"chunk_count":len(chunks),"created_at":datetime.now(timezone.utc).isoformat()}
    settings=get_settings(); path=settings.path(settings.upload_dir); path.mkdir(parents=True,exist_ok=True)
    (path/f"{doc_id}.pdf").write_bytes(pdf_bytes)
    for chunk in chunks: chunk.update({"document_id":doc_id,"document":clean_name})
    get_vector_store().add(chunks);store.save_document(doc_meta)
    return {**doc_meta,"duplicate":False}
