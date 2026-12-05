"""Evidence-grounded specialist checks; uncertain cases are escalated, never auto-cleared."""
import re

def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-zA-Z0-9]{4,}",text.lower()) if t not in {"this","that","with","from","which","what","when","where","does","have","been","into","their","there","about","because","based","following","according","statement","correct","incorrect"}}

def verify_payload(payload: dict) -> dict:
    evidence=payload.get("evidence",[]);evidence_by_id={e.get("id"):e for e in evidence};items=[];needs_review=False
    for kind in ("notes","questions"):
        for item in payload.get("bundle",{}).get(kind,[]):
            citations=item.get("citations",[]);valid=[evidence_by_id.get(c.get("chunk_id")) for c in citations]
            valid=[e for e in valid if e]
            text=" ".join([item.get("heading", ""),item.get("content", ""),item.get("question", ""),item.get("explanation", "")])
            facts=_tokens(text);supports=set().union(*(_tokens(e.get("text", "")) for e in valid)) if valid else set()
            ratio=len(facts & supports)/max(len(facts),1)
            issue=[]
            if not valid:issue.append("citation_missing_or_not_in_retrieved_evidence")
            if ratio<0.3:issue.append("low_evidence_term_overlap")
            if kind=="questions":
                opts=item.get("options",[])
                if len(opts)!=4:issue.append("option_count_not_four")
                if not 0<=item.get("correct_index",-1)<4:issue.append("invalid_correct_index")
            status="review" if issue else "supported_pending_teacher_review"
            needs_review|=bool(issue)
            items.append({"item_id":item.get("id",item.get("heading","note")),"kind":"note" if kind=="notes" else "question","status":status,"evidence_overlap":round(ratio,3),"issues":issue,"citations_checked":len(valid)})
    return {"status":"completed","human_review_required":needs_review,"items":items,"summary":{"checked":len(items),"needs_review":sum(i["status"]=="review" for i in items)},"method":"citation membership and lexical evidence overlap; human approval remains mandatory"}
