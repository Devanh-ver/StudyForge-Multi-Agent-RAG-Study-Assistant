from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator

class Citation(BaseModel):
    document: str
    page: int = Field(ge=1)
    chunk_id: str
    quote: str = ""

class Evidence(BaseModel):
    id: str
    text: str
    source: Citation
    score: float | None = None

class Question(BaseModel):
    id: str
    difficulty: Literal["beginner", "intermediate", "advanced"]
    question: str
    options: list[str] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3)
    explanation: str
    citations: list[Citation] = Field(default_factory=list)
    verification: dict[str, Any] = Field(default_factory=dict)

    @field_validator("difficulty", mode="before")
    @classmethod
    def normalize_difficulty(cls, value: Any) -> Any:
        if isinstance(value, str):
            return {"easy": "beginner", "medium": "intermediate", "hard": "advanced"}.get(value.lower(), value.lower())
        return value

class GeneratedBundle(BaseModel):
    title: str
    summary: str
    notes: list[dict[str, Any]] = Field(default_factory=list)
    questions: list[Question]
    evidence: list[Evidence]
    verification: dict[str, Any] = Field(default_factory=dict)

class ApprovalRequest(BaseModel):
    decision: Literal["approve", "reject"]
    edited_content: dict[str, Any] | None = None
    reviewer: str = "teacher"
    comment: str = ""

class QuizSubmission(BaseModel):
    answers: dict[str, int]

class WorkflowRequest(BaseModel):
    job_id: str
    recipient: str | None = None

class GenerateRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=300)
    document_ids: list[str] = Field(min_length=1)

class AZARequest(BaseModel):
    protocol: Literal["AZA/1"] = "AZA/1"
    message_id: str
    task: Literal["verify_quiz"]
    created_at: str
    payload: dict[str, Any]

class AZAResponse(BaseModel):
    protocol: Literal["AZA/1"] = "AZA/1"
    message_id: str
    status: Literal["ok", "error"]
    result: dict[str, Any]
