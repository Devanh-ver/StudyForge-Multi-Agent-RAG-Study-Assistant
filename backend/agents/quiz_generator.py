"""Specialist quiz creation agent; shares the grounded LLM interface with the study agent."""
import json
from backend.agents.llm import json_completion

SYSTEM="""You are a quiz generator. Create multiple-choice questions only from the supplied evidence. Return JSON {questions:[{id,difficulty,question,options:[exactly four strings],correct_index:0..3,explanation,citations:[{document,page,chunk_id,quote}]}]}. Include beginner, intermediate, and advanced difficulty when the context supports them. Exactly one option is correct. Never use facts outside supplied excerpts; return fewer questions rather than guess."""

class QuizGeneratorAgent:
    name="quiz_generator"
    def generate(self,topic: str,evidence: list[dict],count: int=9) -> list[dict]:
        if not evidence:raise ValueError("Quiz generation requires retrieved evidence")
        result=json_completion(SYSTEM,json.dumps({"topic":topic,"count":count,"evidence":[{"id":e["id"],"text":e["text"],"source":e["source"].model_dump() if hasattr(e["source"],"model_dump") else e["source"]} for e in evidence]},ensure_ascii=False))
        source={e["id"]:e for e in evidence};questions=result.get("questions",[])
        for question in questions:
            if len(question.get("options",[]))!=4 or question.get("correct_index") not in range(4):raise ValueError("Quiz Generator returned an invalid MCQ shape")
            citations=question.get("citations",[])
            if not citations:raise ValueError("Quiz Generator returned an uncited question")
            for citation in citations:
                evidence_item=source.get(citation.get("chunk_id"))
                if not evidence_item:raise ValueError("Quiz Generator cited evidence outside retrieved context")
                src=evidence_item["source"].model_dump() if hasattr(evidence_item["source"],"model_dump") else evidence_item["source"]
                citation.update(src)
        return questions
