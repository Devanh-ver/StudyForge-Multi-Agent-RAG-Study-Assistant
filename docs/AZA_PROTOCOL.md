# AZA/1 specialist protocol

The assignment prompt refers to an “AZA protocol” but does not include a protocol definition, schema, transport, or example. The implementation therefore uses an explicitly versioned **AZA/1 compatibility contract**; it must be reconciled with the instructor's exact AZA specification before claiming course-protocol conformance.

## Transport

- Specialist is a separate OS process (default `127.0.0.1:8765`).
- `POST /v1/messages`, JSON UTF-8, HTTP status codes for transport errors.
- `GET /health` returns service readiness.
- Request and response are validated using Pydantic typed models.

## Request

```json
{
  "protocol": "AZA/1",
  "message_id": "UUID",
  "task": "verify_quiz",
  "created_at": "RFC3339 UTC timestamp",
  "payload": {
    "bundle": {"title": "...", "notes": [], "questions": []},
    "evidence": [{"id": "chunk UUID", "text": "...", "source": {"document": "...", "page": 1, "chunk_id": "...", "quote": "..."}}]
  }
}
```

## Response

```json
{
  "protocol": "AZA/1",
  "message_id": "same UUID as request",
  "status": "ok",
  "result": {
    "status": "completed",
    "human_review_required": false,
    "items": [],
    "summary": {"checked": 0, "needs_review": 0},
    "method": "citation membership and lexical evidence overlap; human approval remains mandatory"
  }
}
```

The verifier checks that citation chunk IDs belong to the evidence sent and calculates a lexical-overlap signal. It flags missing citations, low overlap, malformed MCQ options, and invalid correct-answer indexes. This is an independently running deterministic checker; it is not a second LLM and it does not prove semantic truth. Human approval stays mandatory. On timeout, malformed response, protocol version mismatch, or specialist error, the caller marks the result unavailable/error and requires review.

## Instructor confirmation

Obtain the assignment's AZA document. If its envelope fields or transport differ, update `AZARequest`, `AZAResponse`, `backend/specialist/aza.py`, and this document to that exact specification. Do not represent AZA/1 as the instructor protocol until confirmed.
