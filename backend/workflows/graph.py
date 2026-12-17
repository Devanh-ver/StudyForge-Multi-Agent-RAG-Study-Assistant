import logging
from typing import Any, TypedDict
# Install the Windows restricted-device fallback before LangGraph imports LangSmith.
import backend.compat  # noqa: F401
from langgraph.graph import StateGraph, END
from backend.rag.vector_store import get_vector_store
from backend.agents.study_material import StudyMaterialAgent
from backend.agents.quiz_generator import QuizGeneratorAgent
from backend.specialist.aza import verify_with_specialist

log=logging.getLogger(__name__)

class WorkflowState(TypedDict,total=False):
    job_id: str
    topic: str
    document_ids: list[str]
    evidence: list[dict[str,Any]]
    bundle: dict[str,Any]
    verification: dict[str,Any]
    status: str
    error: str

def retrieve_node(state: WorkflowState) -> WorkflowState:
    hits=get_vector_store().search(state["topic"],document_ids=state.get("document_ids"))
    evidence=[{"id":h["id"],"text":h["text"],"score":h["score"],"source":{"document":h["document"],"page":h["page"],"chunk_id":h["id"],"quote":h["text"][:240]}} for h in hits]
    if not evidence:return {"status":"needs_human","error":"No relevant evidence retrieved; upload or select relevant source documents."}
    return {"evidence":evidence,"status":"retrieved"}

def route_after_retrieval(state: WorkflowState) -> str:return "generate" if state.get("evidence") else END

def generate_node(state: WorkflowState) -> WorkflowState:
    bundle=StudyMaterialAgent().generate(state["topic"],state["evidence"])
    # Explicit agent handoff through LangGraph shared state if notes agent omitted quiz items.
    if not bundle.questions:
        bundle.questions=QuizGeneratorAgent().generate(state["topic"],state["evidence"])
    return {"bundle":bundle.model_dump(mode="json"),"status":"generated"}

def verify_node(state: WorkflowState) -> WorkflowState:
    result=verify_with_specialist(state["bundle"],state["evidence"])
    bundle={**state["bundle"],"verification":result}
    return {"bundle":bundle,"verification":result,"status":"awaiting_teacher"}

def build_graph():
    graph=StateGraph(WorkflowState)
    graph.add_node("retrieve",retrieve_node);graph.add_node("generate",generate_node);graph.add_node("verify",verify_node)
    graph.set_entry_point("retrieve");graph.add_conditional_edges("retrieve",route_after_retrieval,{"generate":"generate",END:END})
    graph.add_edge("generate","verify");graph.add_edge("verify",END)
    return graph.compile()

_graph=None
def run_generation(job_id: str,topic: str,document_ids: list[str]) -> dict[str,Any]:
    global _graph
    if _graph is None:_graph=build_graph()
    log.info("Starting LangGraph generation job=%s topic=%s documents=%d",job_id,topic,len(document_ids))
    return _graph.invoke({"job_id":job_id,"topic":topic,"document_ids":document_ids})
