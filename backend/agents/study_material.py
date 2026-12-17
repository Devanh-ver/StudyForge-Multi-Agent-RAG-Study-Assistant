import json
from backend.agents.llm import json_completion
from backend.agents.quiz_generator import QuizGeneratorAgent
from backend.models.schemas import GeneratedBundle

SYSTEM="""You are a study material generator. Use only the supplied evidence excerpts. Every substantive note and question must cite one or more exact supplied source ids via citations. Never infer unsupported facts. If evidence is insufficient, say so explicitly. Return valid JSON matching: {title,summary,notes:[{heading,content,citations:[{document,page,chunk_id,quote}]}],questions:[{id,difficulty,question,options:[4 strings],correct_index,explanation,citations:[citation]}]}. Generate three difficulty levels when evidence allows. Question options must have exactly four choices and exactly one correct answer."""

class StudyMaterialAgent:
    name="study_material_generator"
    def generate(self,topic: str,evidence: list[dict]) -> GeneratedBundle:
        if not evidence:raise ValueError("No supporting passages were retrieved; generation was not attempted.")
        prompt={"topic":topic,"evidence":[{"id":e["id"],"text":e["text"],"document":e["source"]["document"],"page":e["source"]["page"]} for e in evidence]}
        result=json_completion(SYSTEM,json.dumps(prompt,ensure_ascii=False))
        source={e["id"]:e for e in evidence}
        def citation_source(value):
            return value.model_dump() if hasattr(value,"model_dump") else value
        def validate_citations(items):
            for item in items:
                citations=item.get("citations",[])
                if not citations:raise ValueError("Generated material contains an uncited claim; teacher review required.")
                for citation in citations:
                    ev=source.get(citation.get("chunk_id"))
                    if not ev:raise ValueError("LLM cited evidence outside the retrieved context.")
                    citation.update(citation_source(ev["source"]))
        validate_citations(result.get("notes",[]))
        # The quiz specialist is a separate agent; its output is merged then checked again.
        if not result.get("questions"):
            result["questions"]=QuizGeneratorAgent().generate(topic,evidence)
        validate_citations(result.get("questions",[]))
        result.setdefault("title",topic);result.setdefault("summary","")
        result["evidence"]=[e.model_dump() if hasattr(e,"model_dump") else e for e in evidence]
        return GeneratedBundle.model_validate(result)
