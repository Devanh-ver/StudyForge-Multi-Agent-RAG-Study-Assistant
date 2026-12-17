# StudyForge: multi-agent RAG study and quiz generator

StudyForge ingests searchable course PDFs, indexes page-aware passages, retrieves evidence for a topic, generates cited study notes and MCQs through a configurable LLM API, checks the draft in a separate specialist process, and holds it for explicit teacher approval. Approved content can be orchestrated through n8n, sent by SMTP, and checked for actual receipt in a configured IMAP mailbox.

## Current integration status

The implementation is real and configurable, but external integrations are **not verified until configured and exercised**. This workspace has no LLM key, n8n instance, SMTP credentials, or test mailbox credentials. Therefore no email receipt can be claimed here. The prompt names an AZA protocol but supplies no AZA protocol specification; see [docs/AZA_PROTOCOL.md](docs/AZA_PROTOCOL.md). The checked-in AZA/1 message contract is an explicit provisional assumption, not a claim of conformance to an unseen course spec.

## Architecture

```mermaid
flowchart LR
  UI[Streamlit GUI] --> API[FastAPI]
  API --> DB[(SQLite)]
  API --> PDF[PDF extraction and chunking]
  PDF --> EMB[Sentence Transformer embeddings]
  EMB --> FAISS[(FAISS index + metadata)]
  API --> LG[LangGraph shared state]
  LG --> RET[Evidence retrieval]
  RET --> MAT[Study Material Agent / LLM]
  MAT --> QUIZ[Quiz Generator and Evaluator Agent]
  MAT -->|AZA/1 JSON over HTTP| SPEC[Separate Specialist process]
  SPEC --> LG
  LG --> REVIEW[Teacher approval gate]
  REVIEW -->|approved only| N8N[n8n orchestration]
  N8N --> SMTP[SMTP email]
  SMTP --> IMAP[IMAP Message-ID receipt check]
  IMAP --> DB
```

### Agent responsibilities

1. **Document Analyzer** extracts PDF text and metadata, splits page-preserving chunks, embeds the chunks and stores them in FAISS. SHA-256 deduplication avoids repeated ingestion.
2. **Study Material Generator** retrieves top passages, calls the configured chat-completions-compatible LLM, and rejects citations outside the retrieved chunk set. It produces chapter/topic notes and a summary.
3. **Quiz Generator** is a separate agent module with its own grounded question-generation prompt and MCQ/citation validation. If the study agent does not produce questions, it invokes this dedicated quiz agent.
4. **Quiz Evaluator** grades submissions and returns score, per-question feedback and citations.
5. **Specialist** runs in another process and checks citation IDs, evidence term overlap and MCQ shape. It escalates missing/low evidence. It is a deterministic checker, not a semantic proof engine; every generated bundle remains pending teacher approval.

## RAG and traceability

PDF text is extracted with PyMuPDF. Sentence/paragraph-aware chunks preserve document name and 1-based page. Sentence Transformers produce normalized embeddings; FAISS inner-product search acts as cosine similarity when its native module is permitted. On managed Windows devices that block FAISS DLLs, the same normalized vectors use persistent NumPy cosine search. The evidence excerpts and chunk IDs are supplied to the LLM. Generated note and question citations are checked against those IDs and rendered with document and page in the UI. Scanned image-only PDFs are rejected with an OCR-needed message rather than silently indexed empty.

## Windows installation

Use Python 3.11 (recommended) and a normal PowerShell terminal:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env`. Set `LLM_API_KEY`; adjust `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_FALLBACK_MODEL` for your provider. The Gemini default uses `gemini-3.8-flash` with `gemini-3.5-flash` as fallback for temporary rate-limit or service-busy responses. Store all secrets only in `.env`; it is gitignored.

## Run the app

Open three PowerShell windows from the project directory after activating the environment:

```powershell
# Window 1: API
python -m backend
```

```powershell
# Window 2: separate specialist process
python -m backend.specialist.service
```

```powershell
# Window 3: Streamlit GUI
streamlit run frontend/app.py
```

The GUI opens locally. Upload selectable/searchable PDFs under Documents, generate a topic under Study & Quiz, review evidence and specialist checks under Teacher Review, approve or reject, and use Workflow Status to inspect orchestration and delivery state. Configure `APPROVAL_TOKEN` to require a teacher token; otherwise local approval is open and should be used only on a trusted machine.

## n8n setup

1. Start n8n and import `n8n/workflows/study_assistant.json`.
2. Set n8n environment variables `STUDY_API_BASE_URL` (reachable API URL) and `N8N_SHARED_SECRET`, matching `N8N_WEBHOOK_SECRET` in the app `.env`.
3. Activate the workflow and copy its production webhook URL into `N8N_WEBHOOK_URL`.
4. Set both `N8N_WEBHOOK_SECRET` in the app `.env` and `N8N_SHARED_SECRET` in n8n to the same value. Restart the API after changing `.env`.
5. The app calls n8n for an approved distribution. The workflow validates/stamps the n8n execution, calls the app callback at `/api/n8n/record`, then returns the recorded status. For Docker Desktop, `host.docker.internal` resolves to the Windows host by default; set `STUDY_API_BASE_URL` explicitly if your topology differs.

The workflow must be active before its production webhook URL can be relied on. The callback endpoint requires a matching shared secret; a webhook response only counts as `recorded` if n8n returns both `accepted: true` and `application_recorded: true`.

The n8n workflow JSON is importable but cannot be reported as live until it is activated and run against a reachable backend. SMTP sending and n8n triggering are separate actions recorded in each workflow run.

## Real test email and receipt verification

Set SMTP host/port/user/password/from and a controlled test inbox in `EMAIL_TEST_RECIPIENT`. Configure IMAP host/port/user/password/folder for that same inbox. Use a mailbox you control and mail-provider credentials approved for SMTP/IMAP (often an app password). The app only sends approved content. After SMTP returns a message ID, it polls the inbox for that exact `Message-ID` header. The run becomes `verified` only when the message is found. SMTP acceptance by itself is recorded as sent but unverified. No credentials means `not_configured`, never success.

## Tests

```powershell
pytest -q
```

Automated tests cover PDF extraction/chunking, empty/scanned PDFs, specialist evidence checks and AZA schemas, approval gating, and n8n workflow JSON structure. These are local unit/contract checks; they do not call a real LLM, n8n server, specialist HTTP process, SMTP provider, or IMAP inbox. Those require credentials/services and must be exercised separately before claiming live integration success.

In the build environment, Python syntax and specialist/n8n/email unit checks passed. The full suite could not be collected because project dependencies (including PyMuPDF) are not installed here; install `requirements.txt` in the documented virtual environment before running the complete suite.

## Limits and operational notes

- The specialist uses lexical overlap and citation membership, not a second model. Review its flags; do not treat a clean result as correctness proof.
- No OCR is included. Add an OCR step for image-only scanned notes if needed.
- Sentence Transformer weights download on first use. Run once with network access; later embedding use is local. The first load can be slow on a CPU-only laptop.
- LLM output is constrained to retrieved context and citations are validated, but teachers must review all content before distribution.
- SQLite and one local FAISS index suit a single-user assignment demo; production multi-user deployments need authentication, authorization, tenant isolation, and managed storage.
