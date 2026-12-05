from backend.rag.ingest import analyze_pdf

class DocumentAnalyzerAgent:
    name="document_analyzer"
    def ingest(self,name: str,pdf_bytes: bytes) -> dict:
        return analyze_pdf(name,pdf_bytes)
