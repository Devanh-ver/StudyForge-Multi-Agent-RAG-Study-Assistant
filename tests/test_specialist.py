from backend.specialist.verifier import verify_payload
from backend.models.schemas import AZARequest,AZAResponse

def payload(citation="chunk-1"):
    return {"bundle":{"title":"T","notes":[{"id":"n1","heading":"Mitosis","content":"Mitosis divides cells into two daughter cells.","citations":[{"chunk_id":citation}]}],"questions":[{"id":"q1","question":"What process divides cells?","explanation":"Mitosis divides cells.","options":["Mitosis","Osmosis","Diffusion","Respiration"],"correct_index":0,"citations":[{"chunk_id":citation}]}]},"evidence":[{"id":"chunk-1","text":"Mitosis is a process of cell division that produces daughter cells.","source":{"document":"biology.pdf","page":1,"chunk_id":"chunk-1","quote":"Mitosis is a process"}}]}

def test_specialist_accepts_supported_citations_but_preserves_review_gate():
    result=verify_payload(payload())
    assert result["status"]=="completed" and result["summary"]["checked"]==2

def test_specialist_flags_missing_evidence():
    result=verify_payload(payload("wrong-id"))
    assert result["human_review_required"] is True
    assert "citation_missing_or_not_in_retrieved_evidence" in result["items"][0]["issues"]

def test_aza_schema_round_trip():
    request=AZARequest(message_id="msg-1",task="verify_quiz",created_at="2026-12-05T00:00:00Z",payload={})
    response=AZAResponse(message_id=request.message_id,status="ok",result={"ok":True})
    assert response.message_id==request.message_id
