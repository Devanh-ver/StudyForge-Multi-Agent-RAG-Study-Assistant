import pymupdf
import pytest
from backend.rag.ingest import chunk_pages,extract_pages

def sample_pdf(text="Mitosis is a process of cell division. It produces two genetically identical daughter cells."):
    doc=pymupdf.open();page=doc.new_page();page.insert_text((72,72),text);result=doc.tobytes();doc.close();return result

def test_pdf_extraction_preserves_page_numbers():
    pages=extract_pages(sample_pdf())
    assert pages[0]["page"]==1 and "Mitosis" in pages[0]["text"]

def test_chunking_keeps_source_page_and_bounds():
    chunks=chunk_pages([{"page":3,"text":"Alpha process occurs. Beta process follows. Gamma process completes."}],size=35,overlap=5)
    assert chunks and all(c["page"]==3 and len(c["text"])<=35 for c in chunks)

def test_empty_pdf_rejected():
    with pytest.raises(ValueError):extract_pages(b"")

def test_scanned_pdf_rejected_without_ocr():
    doc=pymupdf.open();doc.new_page();data=doc.tobytes();doc.close()
    with pytest.raises(ValueError,match="No extractable text"):extract_pages(data)
